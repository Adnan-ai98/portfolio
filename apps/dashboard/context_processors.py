def dashboard(request):
    """Unread-message badge for the dashboard sidebar (only on dashboard pages)."""
    if not request.path.startswith("/admin-panel/"):
        return {}
    user = getattr(request, "user", None)
    if not (user and user.is_authenticated and user.is_staff):
        return {}
    from apps.contact.models import ContactMessage

    return {"unread_message_count": ContactMessage.objects.filter(is_read=False).count()}
