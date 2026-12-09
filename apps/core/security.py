"""Security helpers shared across apps."""

from django.conf import settings


def get_client_ip(request) -> str | None:
    """
    Return the client IP for login throttling.

    By default trusts only REMOTE_ADDR. If the site runs behind N trusted
    reverse proxies, set TRUSTED_PROXY_COUNT=N so the correct address is read
    from X-Forwarded-For. Client-supplied entries to the left of the trusted
    proxies are ignored, so the header cannot be spoofed to evade lockouts.
    """
    proxy_count = getattr(settings, "TRUSTED_PROXY_COUNT", 0)
    remote_addr = request.META.get("REMOTE_ADDR")
    if proxy_count <= 0:
        return remote_addr

    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    hops = [hop.strip() for hop in forwarded.split(",") if hop.strip()]
    if len(hops) >= proxy_count:
        return hops[-proxy_count]
    return remote_addr
