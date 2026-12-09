from django.conf import settings


class ContentSecurityPolicyMiddleware:
    """
    Adds a Content-Security-Policy header.

    * Scripts only from this site (no inline scripts, no eval).
    * Iframes only from the YouTube privacy domain and the Vimeo player.
    * Pages may not be framed, except views explicitly marked SAMEORIGIN
      (the dashboard's live theme preview).
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.enabled = getattr(settings, "CSP_ENABLED", True)

    def __call__(self, request):
        response = self.get_response(request)
        if not self.enabled or "Content-Security-Policy" in response:
            return response
        same_origin = response.get("X-Frame-Options", "").upper() == "SAMEORIGIN"
        directives = [
            "default-src 'self'",
            "script-src 'self'",
            "style-src 'self' 'unsafe-inline'",
            "img-src 'self' data: blob:",
            "media-src 'self' blob:",
            "font-src 'self'",
            "connect-src 'self'",
            "frame-src https://www.youtube-nocookie.com https://player.vimeo.com 'self'",
            "object-src 'none'",
            "base-uri 'self'",
            "form-action 'self'",
            "frame-ancestors 'self'" if same_origin else "frame-ancestors 'none'",
        ]
        response["Content-Security-Policy"] = "; ".join(directives)
        return response
