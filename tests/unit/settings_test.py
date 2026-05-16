from __future__ import annotations

import pytest

from settings import Settings


class TestSettings:
    def test_default_model_version(self) -> None:
        settings = Settings()
        assert settings.model_version == "v1"

    def test_default_model_backend(self) -> None:
        settings = Settings()
        assert settings.model_backend == "local"

    def test_default_region(self) -> None:
        settings = Settings()
        assert settings.aws_region == "us-east-1"

    def test_default_log_level(self) -> None:
        settings = Settings()
        assert settings.log_level == "INFO"

    def test_default_lookback(self) -> None:
        settings = Settings()
        assert settings.lookback == 60

    def test_model_version_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("MODEL_VERSION", "v42")
        settings = Settings()
        assert settings.model_version == "v42"

    def test_model_backend_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("MODEL_BACKEND", "s3")
        settings = Settings()
        assert settings.model_backend == "s3"

    def test_model_bucket_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("MODEL_BUCKET", "my-bucket")
        settings = Settings()
        assert settings.model_bucket == "my-bucket"

    def test_region_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("AWS_REGION", "us-west-2")
        settings = Settings()
        assert settings.aws_region == "us-west-2"

    def test_lookback_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("LOOKBACK", "90")
        settings = Settings()
        assert settings.lookback == 90
