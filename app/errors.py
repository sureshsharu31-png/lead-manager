"""Consistent JSON error responses: {"error": {"message": ..., "fields": {...}}}."""
from flask import jsonify


class ApiError(Exception):
    def __init__(self, message: str, status: int = 400, fields: dict | None = None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.fields = fields or {}


def error_response(message: str, status: int, fields: dict | None = None):
    body = {"error": {"message": message}}
    if fields:
        body["error"]["fields"] = fields
    return jsonify(body), status


def register_error_handlers(app) -> None:
    @app.errorhandler(ApiError)
    def _api_error(err):
        return error_response(err.message, err.status, err.fields)

    @app.errorhandler(404)
    def _not_found(_err):
        return error_response("Not found.", 404)

    @app.errorhandler(405)
    def _method_not_allowed(_err):
        return error_response("Method not allowed.", 405)

    @app.errorhandler(Exception)
    def _unexpected(err):
        # Let Flask handle HTTP exceptions it already knows; log + mask the rest.
        from werkzeug.exceptions import HTTPException

        if isinstance(err, HTTPException):
            return error_response(err.description or err.name, err.code or 500)
        app.logger.exception("Unhandled error")
        return error_response("Something went wrong on our side.", 500)
