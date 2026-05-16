from __future__ import annotations

import pytest

from settings import Settings


class TestSettings:
    def test_default_endpoint_name(self) -> None:
        settings = Settings()
        assert settings.sagemaker_endpoint_name == "challenge-4-endpoint"

    def test_default_region(self) -> None:
        settings = Settings()
        assert settings.aws_region == "us-east-1"

    def test_default_log_level(self) -> None:
        settings = Settings()
        assert settings.log_level == "INFO"

    def test_default_lookback(self) -> None:
        settings = Settings()
        assert settings.lookback == 60

    def test_endpoint_name_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        # arrange
        monkeypatch.setenv("SAGEMAKER_ENDPOINT_NAME", "my-custom-endpoint")
        # act
        settings = Settings()
        # assert
        assert settings.sagemaker_endpoint_name == "my-custom-endpoint"

    def test_region_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("AWS_REGION", "us-west-2")
        settings = Settings()
        assert settings.aws_region == "us-west-2"

    def test_lookback_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("LOOKBACK", "90")
        settings = Settings()
        assert settings.lookback == 90
