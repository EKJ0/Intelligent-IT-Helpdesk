"""Access check for the administrator demo routes.

This is not the university sign-in planned in UC-17. Without HELPWISE_ADMIN_TOKEN
the demo routes stay open, as in the original prototype.
"""
import hmac
from functools import wraps

from flask import current_app, jsonify, request


def admin_required(view):
    """Ask for HTTP Basic credentials: any user name, with the token as password."""
    @wraps(view)
    def checked(*args, **kwargs):
        token = current_app.config['ADMIN_TOKEN']
        given = (request.authorization.password if request.authorization else None) or ''
        if token and not hmac.compare_digest(given.encode(), token.encode()):
            response = jsonify(error='Administrator token required')
            response.status_code = 401
            response.headers['WWW-Authenticate'] = 'Basic realm="HelpWise admin"'
            return response
        return view(*args, **kwargs)
    return checked
