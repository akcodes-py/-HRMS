from .utils import log_action

WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
EXCLUDED_PREFIXES = (
    "/api/auth/login/",
    "/api/auth/refresh/",
    "/api/auth/logout/",
    "/api/health/",
)


class AuditMiddleware:
    """Automatically records mutating API calls that were not logged explicitly."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        try:
            if (
                request.path.startswith("/api/")
                and not request.path.startswith(EXCLUDED_PREFIXES)
                and request.method in WRITE_METHODS
                and not getattr(request, "_audit_logged", False)
                and response.status_code < 500
            ):
                action = {
                    "POST": "CREATE",
                    "PUT": "UPDATE",
                    "PATCH": "UPDATE",
                    "DELETE": "DELETE",
                }[request.method]
                log_action(
                    request,
                    action=action,
                    model_name=request.path.strip("/").split("/")[-2]
                    if request.path.count("/") >= 3
                    else "",
                    description=f"{request.method} {request.path}",
                    status_code=response.status_code,
                )
        except Exception:  # pragma: no cover - never break responses
            pass
        return response
