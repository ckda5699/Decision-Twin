from __future__ import annotations


class AppError(Exception):
    """Base application error exposed as JSON to API callers."""

    status_code = 400
    code = "app_error"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class ConfigurationError(AppError):
    status_code = 503
    code = "configuration_error"


class PersistenceError(AppError):
    status_code = 503
    code = "persistence_error"


class WorkflowExecutionError(AppError):
    status_code = 502
    code = "workflow_execution_error"


class ResourceNotFoundError(AppError):
    status_code = 404
    code = "resource_not_found"
