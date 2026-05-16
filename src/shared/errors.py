from __future__ import annotations


class AppError(Exception):
    """Base class for all application errors."""


class DomainError(AppError):
    """Base class for domain-level errors."""


class ValidationError(DomainError):
    """Raised when a value object or entity validation fails."""


class TickerNotFoundError(DomainError):
    """Raised when price history cannot be fetched for a ticker."""


class InsufficientHistoryError(DomainError):
    """Raised when available history is shorter than the required lookback window."""


class EndpointUnavailableError(AppError):
    """Raised when the SageMaker endpoint is not in service."""


class PredictionError(AppError):
    """Raised when the SageMaker endpoint returns an unexpected response."""
