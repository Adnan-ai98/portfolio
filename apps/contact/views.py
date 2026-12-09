from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.core.security import get_client_ip
from apps.core.site import get_site_bundle

from .forms import ContactForm
from .services import is_rate_limited, save_message


@require_POST
def submit(request):
    site = get_site_bundle(request).settings
    if not site.contact_form_enabled:
        raise Http404("The contact form is disabled.")

    is_htmx = request.headers.get("HX-Request") == "true"
    form = ContactForm(request.POST)
    success = False

    if form.is_valid():
        if form.is_spam:
            success = True  # look successful to bots, store nothing
        elif is_rate_limited(get_client_ip(request)):
            form.add_error(None, "You've sent several messages recently. Please try again a little later.")
        else:
            save_message(form, request)
            success = True

    if is_htmx:
        context = {"contact_form": ContactForm() if success else form, "contact_success": success}
        return render(request, "portfolio/partials/contact_form.html", context)

    if success:
        messages.success(request, site.contact_success_message, extra_tags="contact")
        return redirect(reverse("portfolio:home") + "#contact")

    from apps.portfolio.views import render_home

    return render_home(request, contact_form=form, status=400)
