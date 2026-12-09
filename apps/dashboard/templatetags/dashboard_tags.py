from django import template

register = template.Library()


@register.simple_tag
def upload_companion(form, bound_field):
    """The '<name>_upload' field paired with a media picker, if any."""
    name = f"{bound_field.name}_upload"
    return form[name] if name in form.fields else None


@register.filter
def startswith(value, prefix) -> bool:
    return str(value or "").startswith(str(prefix or ""))


@register.filter
def get_attr(obj, name):
    value = getattr(obj, name, None)
    return value() if callable(value) else value
