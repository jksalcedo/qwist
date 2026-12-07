"""Public application exceptions.

Messages are deliberately generic. Detailed diagnostics belong in server-side
logs that contain no credentials or personal data, never in UI responses.
"""

from __future__ import annotations


class AppError(Exception):
    """Base class for expected application failures."""

    code = "error"
    public_message = "The request could not be completed."

    def __init__(self, public_message: str | None = None) -> None:
        super().__init__(public_message or self.public_message)
        if public_message:
            self.public_message = public_message


class ValidationError(AppError):
    code = "validation_error"
    public_message = "Invalid input."


class AuthenticationError(AppError):
    code = "authentication_error"
    public_message = "Invalid credentials."


class AuthorizationError(AppError):
    code = "authorization_error"
    public_message = "Access denied."


class NotFoundError(AppError):
    code = "not_found"
    public_message = "Resource not found."


class ConflictError(AppError):
    code = "conflict"
    public_message = "The request conflicts with the current state."


class ConfigError(AppError):
    code = "configuration_error"
    public_message = "The service is not configured correctly."
