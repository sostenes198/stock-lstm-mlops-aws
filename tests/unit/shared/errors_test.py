from __future__ import annotations

import pytest

from shared.errors import (
    AppError,
    DomainError,
    InsufficientHistoryError,
    ModelUnavailableError,
    PredictionError,
    TickerNotFoundError,
    ValidationError,
)


class TestErrorHierarchy:
    def test_domain_error_is_app_error(self) -> None:
        assert issubclass(DomainError, AppError)

    def test_validation_error_is_domain_error(self) -> None:
        assert issubclass(ValidationError, DomainError)

    def test_ticker_not_found_is_domain_error(self) -> None:
        assert issubclass(TickerNotFoundError, DomainError)

    def test_insufficient_history_is_domain_error(self) -> None:
        assert issubclass(InsufficientHistoryError, DomainError)

    def test_model_unavailable_is_app_error(self) -> None:
        assert issubclass(ModelUnavailableError, AppError)

    def test_prediction_error_is_app_error(self) -> None:
        assert issubclass(PredictionError, AppError)


class TestErrorRaising:
    def test_raise_validation_error_with_message(self) -> None:
        message = "invalid ticker"
        with pytest.raises(ValidationError, match=message):
            raise ValidationError(message)

    def test_raise_ticker_not_found_caught_as_domain_error(self) -> None:
        with pytest.raises(DomainError):
            raise TickerNotFoundError("INVALID")

    def test_raise_insufficient_history_caught_as_app_error(self) -> None:
        with pytest.raises(AppError):
            raise InsufficientHistoryError("need 60 days")

    def test_raise_model_unavailable_caught_as_app_error(self) -> None:
        with pytest.raises(AppError):
            raise ModelUnavailableError("model could not be loaded")

    def test_raise_prediction_error_caught_as_app_error(self) -> None:
        with pytest.raises(AppError):
            raise PredictionError("unexpected response from model")
