from __future__ import annotations

from pytest_mock import MockerFixture

from AppBuilder import AppBuilder
from assets.mocks.ModelClientMock import ModelClientMock
from assets.mocks.YFinanceClientMock import YFinanceClientMock
from settings import Settings


class TestAppBuilderProperties:
    def test_settings_is_lazy_and_cached(self, mocker: MockerFixture) -> None:
        mock_cls = mocker.patch("AppBuilder.Settings")
        builder = AppBuilder()
        s1 = builder.settings
        s2 = builder.settings
        mock_cls.assert_called_once()
        assert s1 is s2

    def test_yfinance_client_is_lazy_and_cached(self, mocker: MockerFixture) -> None:
        mocker.patch("AppBuilder.Settings")
        mock_cls = mocker.patch("AppBuilder.YFinanceClient")
        builder = AppBuilder()
        c1 = builder.yfinance_client
        c2 = builder.yfinance_client
        mock_cls.assert_called_once()
        assert c1 is c2

    def test_model_client_is_lazy_and_cached(self, mocker: MockerFixture) -> None:
        mocker.patch("AppBuilder.Settings")
        mock_cls = mocker.patch("AppBuilder.ModelClient")
        builder = AppBuilder()
        c1 = builder.model_client
        c2 = builder.model_client
        mock_cls.assert_called_once()
        assert c1 is c2

    def test_service_is_lazy_and_cached(self, mocker: MockerFixture) -> None:
        mocker.patch("AppBuilder.Settings")
        mocker.patch("AppBuilder.YFinanceClient")
        mocker.patch("AppBuilder.ModelClient")
        builder = AppBuilder()
        svc1 = builder.service
        svc2 = builder.service
        assert svc1 is svc2


class TestAppBuilderOverride:
    def test_override_replaces_yfinance_client(self) -> None:
        builder = AppBuilder()
        mock_yf = YFinanceClientMock()
        builder.override_instances(yfinance_client=mock_yf)
        assert builder.yfinance_client is mock_yf

    def test_override_replaces_model_client(self) -> None:
        builder = AppBuilder()
        mock_model = ModelClientMock()
        builder.override_instances(model_client=mock_model)
        assert builder.model_client is mock_model

    def test_override_resets_service(self) -> None:
        builder = AppBuilder()
        mock_yf = YFinanceClientMock()
        mock_model = ModelClientMock(status="Loaded")
        builder.override_instances(yfinance_client=mock_yf, model_client=mock_model)
        service = builder.service
        assert service.get_model_health() == "Loaded"

    def test_override_returns_builder_for_chaining(self) -> None:
        builder = AppBuilder()
        result = builder.override_instances(yfinance_client=YFinanceClientMock())
        assert result is builder


class TestAppBuilderFastApi:
    def test_fast_api_returns_fastapi_instance(self) -> None:
        from unittest.mock import MagicMock  # noqa: PLC0415
        from fastapi import FastAPI  # noqa: PLC0415

        mock_cw = MagicMock()
        builder = AppBuilder().override_instances(
            yfinance_client=YFinanceClientMock(),
            model_client=ModelClientMock(),
            cloudwatch_client=mock_cw,
        )
        app = builder.fast_api
        assert isinstance(app, FastAPI)

    def test_fast_api_uses_boto3_when_backend_is_s3(self, mocker: MockerFixture) -> None:
        mock_boto3 = mocker.patch("AppBuilder.boto3")
        mocker.patch("AppBuilder.Settings", return_value=Settings(model_backend="s3"))
        builder = AppBuilder().override_instances(
            yfinance_client=YFinanceClientMock(),
            model_client=ModelClientMock(),
        )
        _ = builder.fast_api
        mock_boto3.client.assert_called_once_with("cloudwatch", region_name=builder.settings.aws_region)

    def test_fast_api_skips_boto3_when_backend_is_local(self, mocker: MockerFixture) -> None:
        mock_boto3 = mocker.patch("AppBuilder.boto3")
        builder = AppBuilder().override_instances(
            yfinance_client=YFinanceClientMock(),
            model_client=ModelClientMock(),
        )
        _ = builder.fast_api
        mock_boto3.client.assert_not_called()

    def test_fast_api_routes_registered(self) -> None:
        from unittest.mock import MagicMock  # noqa: PLC0415
        from fastapi.testclient import TestClient  # noqa: PLC0415

        builder = AppBuilder().override_instances(
            yfinance_client=YFinanceClientMock(),
            model_client=ModelClientMock(),
            cloudwatch_client=MagicMock(),
        )
        client = TestClient(builder.fast_api)
        assert client.get("/api/v1/health").status_code == 200

    def test_lifespan_preloads_model_on_startup(self) -> None:
        from unittest.mock import MagicMock  # noqa: PLC0415
        from fastapi.testclient import TestClient  # noqa: PLC0415

        mock_model = ModelClientMock()
        builder = AppBuilder().override_instances(
            yfinance_client=YFinanceClientMock(),
            model_client=mock_model,
            cloudwatch_client=MagicMock(),
        )
        with TestClient(builder.fast_api) as client:
            assert client.get("/api/v1/health").status_code == 200
        assert builder.model_client is mock_model
