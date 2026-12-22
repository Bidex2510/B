"""Password login (HTTP Basic) protecting every page and API route."""

import base64
import binascii
import os
import secrets

from fastapi import Request
from fastapi.responses import JSONResponse

# Hosting platforms and Docker call this without a password.
PUBLIC_PATHS = {"/api/health"}


def _password_from(header):
    """Return the password in a Basic Authorization header, or None."""
    scheme, _, encoded = header.partition(" ")
    if scheme.lower() != "basic":
        return None
    try:
        decoded = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        return None
    _, separator, password = decoded.partition(b":")
    return password if separator else None


async def require_login(request: Request, call_next):
    """Reject any request without the right password. The username is ignored."""
    if request.url.path in PUBLIC_PATHS:
        return await call_next(request)

    expected = os.getenv("JARVIS_PASSWORD", "")
    if not expected:
        return JSONResponse(
            {"detail": "Jarvis is locked. Set JARVIS_PASSWORD in your .env file "
                       "(or hosting dashboard) and restart."},
            status_code=503,
        )

    # Browsers resend the saved login automatically, so stop other websites
    # from using it to trigger actions.
    if (request.method not in ("GET", "HEAD")
            and request.headers.get("sec-fetch-site") in ("cross-site", "same-site")):
        return JSONResponse({"detail": "Cross-site request blocked."}, status_code=403)

    given = _password_from(request.headers.get("authorization", ""))
    if given is None or not secrets.compare_digest(given, expected.encode()):
        return JSONResponse(
            {"detail": "Login required."},
            status_code=401,
            headers={"WWW-Authenticate": 'Basic realm="Jarvis", charset="UTF-8"'},
        )
    return await call_next(request)
