"""
A small, explicit CRUD engine for the dashboard.

Each content type declares a CrudViewSet (model, form, columns, search,
filters, toggles, ordering scope). The viewset produces staff-only views and
URL patterns for list / create / edit / delete / move / toggle.
"""

from dataclasses import dataclass
from typing import Callable

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import ProtectedError, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import select_template
from django.urls import path, reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.portfolio.services import move_item, next_order

from .decorators import staff_required


@dataclass
class Column:
    label: str
    value: str | Callable
    kind: str = "text"  # text | link | bool | badge | date | thumb | muted

    def resolve(self, obj):
        if callable(self.value):
            return self.value(obj)
        result = obj
        for part in self.value.split("."):
            result = getattr(result, part, None)
            if callable(result):
                result = result()
        return result


@dataclass
class Filter:
    param: str
    label: str
    choices: list[tuple[str, str]]
    apply: Callable  # (queryset, value) -> queryset


@dataclass
class Toggle:
    field: str
    on_label: str
    off_label: str


def safe_next(request, fallback: str) -> str:
    target = request.POST.get("next") or request.GET.get("next")
    if target and url_has_allowed_host_and_scheme(target, {request.get_host()}, request.is_secure()):
        return target
    return fallback


class CrudViewSet:
    model = None
    form_class = None
    name = ""           # used in URL names: f"{name}_list"
    url_prefix = ""     # used in paths
    singular = ""
    plural = ""
    description = ""
    columns: list[Column] = []
    search_fields: tuple[str, ...] = ()
    filters: list[Filter] = []
    toggles: list[Toggle] = []
    orderable = True
    paginate_by = 20
    select_related: tuple[str, ...] = ()
    prefetch_related: tuple[str, ...] = ()
    include_list_view = True
    list_url_name: str | None = None  # where to return after saving
    delete_note = ""
    form_template_dir = None

    # -- helpers --------------------------------------------------------
    def url(self, action: str, *args) -> str:
        return reverse(f"dashboard:{self.name}_{action}", args=args)

    def list_url(self) -> str:
        return reverse(self.list_url_name) if self.list_url_name else self.url("list")

    def get_queryset(self):
        qs = self.model._default_manager.all()
        if self.select_related:
            qs = qs.select_related(*self.select_related)
        if self.prefetch_related:
            qs = qs.prefetch_related(*self.prefetch_related)
        return qs

    def order_scope(self, obj):
        return self.model._default_manager.all()

    def initial_for_create(self, request) -> dict:
        return {}

    def base_context(self, request) -> dict:
        return {
            "viewset": self,
            "page_title": self.plural,
            "create_url": self.url("create"),
            "list_url": self.list_url(),
            "technology_names": self.technology_names(),
        }

    def technology_names(self):
        if self.form_class and "technologies_text" in getattr(self.form_class, "declared_fields", {}) or hasattr(self.form_class, "setup_technologies"):
            from apps.portfolio.models import Technology

            return list(Technology.objects.values_list("name", flat=True))
        return []

    def templates(self, action: str) -> list[str]:
        names = []
        if self.form_template_dir:
            names.append(f"dashboard/{self.form_template_dir}/{action}.html")
        names.append(f"dashboard/crud/{action}.html")
        return names

    def render(self, request, action, context, status=200):
        template = select_template(self.templates(action))
        return render(request, template.template.name, context, status=status)

    # -- views ----------------------------------------------------------
    def list_view(self, request):
        qs = self.get_queryset()
        query = request.GET.get("q", "").strip()
        if query and self.search_fields:
            condition = Q()
            for f in self.search_fields:
                condition |= Q(**{f"{f}__icontains": query})
            qs = qs.filter(condition).distinct()
        active_filters = {}
        for flt in self.filters:
            value = request.GET.get(flt.param, "")
            if value and value in dict(flt.choices):
                qs = flt.apply(qs, value)
                active_filters[flt.param] = value
        page = Paginator(qs, self.paginate_by).get_page(request.GET.get("page"))
        rows = [
            {"obj": obj, "cells": [(col, col.resolve(obj)) for col in self.columns]}
            for obj in page.object_list
        ]
        context = {
            **self.base_context(request),
            "page": page,
            "rows": rows,
            "query": query,
            "active_filters": active_filters,
            "is_filtered": bool(query or active_filters),
            "total_count": self.model._default_manager.count(),
        }
        return self.render(request, "list", context)

    def form_view(self, request, pk=None):
        instance = get_object_or_404(self.get_queryset(), pk=pk) if pk else None
        if request.method == "POST":
            form = self.form_class(request.POST, request.FILES, instance=instance)
            if form.is_valid():
                obj = form.save()
                verb = "updated" if instance else "created"
                messages.success(request, f"{self.singular.capitalize()} “{obj}” {verb}.")
                if "_continue" in request.POST:
                    return redirect(self.url("edit", obj.pk))
                if "_addanother" in request.POST:
                    return redirect(self.url("create"))
                return redirect(self.list_url())
            messages.error(request, "Please correct the errors below.")
        else:
            initial = {} if instance else self.initial_for_create(request)
            if not instance and self.orderable and "order" in self.form_class.base_fields:
                initial.setdefault("order", next_order(self.model._default_manager.all()))
            form = self.form_class(instance=instance, initial=initial)
        context = {
            **self.base_context(request),
            "form": form,
            "object": instance,
            "page_title": f"Edit {self.singular}" if instance else f"Add {self.singular}",
        }
        return self.render(request, "form", context, status=400 if request.method == "POST" else 200)

    def delete_view(self, request, pk):
        obj = get_object_or_404(self.get_queryset(), pk=pk)
        if request.method == "POST":
            label = str(obj)
            try:
                obj.delete()
            except ProtectedError:
                messages.error(request, f"“{label}” is still in use and cannot be deleted.")
                return redirect(self.list_url())
            messages.success(request, f"{self.singular.capitalize()} “{label}” deleted.")
            return redirect(self.list_url())
        context = {**self.base_context(request), "object": obj, "page_title": f"Delete {self.singular}"}
        return self.render(request, "confirm_delete", context)

    def move_view(self, request, pk, direction):
        if direction not in {"up", "down"}:
            raise Http404
        obj = get_object_or_404(self.model, pk=pk)
        if move_item(obj, direction, self.order_scope(obj)):
            messages.success(request, f"Moved “{obj}” {direction}.")
        return redirect(safe_next(request, self.list_url()))

    def toggle_view(self, request, pk, field_name):
        toggle = next((t for t in self.toggles if t.field == field_name), None)
        if toggle is None:
            raise Http404
        obj = get_object_or_404(self.model, pk=pk)
        setattr(obj, field_name, not getattr(obj, field_name))
        obj.save(update_fields=[field_name])
        state = toggle.on_label if getattr(obj, field_name) else toggle.off_label
        messages.success(request, f"“{obj}” is now {state.lower()}.")
        return redirect(safe_next(request, self.list_url()))

    # -- routing --------------------------------------------------------
    def get_urls(self):
        p, n = self.url_prefix, self.name
        urls = [
            path(f"{p}/new/", staff_required(self.form_view), name=f"{n}_create"),
            path(f"{p}/<int:pk>/edit/", staff_required(self.form_view), name=f"{n}_edit"),
            path(f"{p}/<int:pk>/delete/", staff_required(self.delete_view), name=f"{n}_delete"),
            path(f"{p}/<int:pk>/move/<str:direction>/", staff_required(require_POST(self.move_view)), name=f"{n}_move"),
            path(f"{p}/<int:pk>/toggle/<str:field_name>/", staff_required(require_POST(self.toggle_view)), name=f"{n}_toggle"),
        ]
        if self.include_list_view:
            urls.insert(0, path(f"{p}/", staff_required(self.list_view), name=f"{n}_list"))
        return urls
