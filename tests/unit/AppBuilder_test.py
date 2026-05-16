from __future__ import annotations

from pytest_mock import MockerFixture

from AppBuilder import AppBuilder
from assets.mocks.SageMakerEndpointClientMock import SageMakerEndpointClientMock
from assets.mocks.YFinanceClientMock import YFinanceClientMock


class TestAppBuilderProperties:
    def test_settings_is_lazy_and_cached(self, mocker: MockerFixture) -> None:
        # arrange
        mock_cls = mocker.patch("AppBuilder.Settings")
        builder = AppBuilder()
        # act
        s1 = builder.settings
        s2 = builder.settings
        # assert
        mock_cls.assert_called_once()
        assert s1 is s2

    def test_yfinance_client_is_lazy_and_cached(self, mocker: MockerFixture) -> None:
        # arrange
        mocker.patch("AppBuilder.Settings")
        mock_cls = mocker.patch("AppBuilder.YFinanceClient")
        builder = AppBuilder()
        # act
        c1 = builder.yfinance_client
        c2 = builder.yfinance_client
        # assert
        mock_cls.assert_called_once()
        assert c1 is c2

    def test_sagemaker_client_is_lazy_and_cached(self, mocker: MockerFixture) -> None:
        # arrange
        mocker.patch("AppBuilder.Settings")
        mock_cls = mocker.patch("AppBuilder.SageMakerEndpointClient")
        builder = AppBuilder()
        # act
        c1 = builder.sagemaker_client
        c2 = builder.sagemaker_client
        # assert
        mock_cls.assert_called_once()
        assert c1 is c2

    def test_service_is_lazy_and_cached(self, mocker: MockerFixture) -> None:
        # arrange
        mocker.patch("AppBuilder.Settings")
        mocker.patch("AppBuilder.YFinanceClient")
        mocker.patch("AppBuilder.SageMakerEndpointClient")
        builder = AppBuilder()
        # act
        svc1 = builder.service
        svc2 = builder.service
        # assert
        assert svc1 is svc2


class TestAppBuilderOverride:
    def test_override_replaces_yfinance_client(self) -> None:
        # arrange
        builder = AppBuilder()
        mock_yf = YFinanceClientMock()
        # act
        builder.override_instances(yfinance_client=mock_yf)
        # assert
        assert builder.yfinance_client is mock_yf

    def test_override_replaces_sagemaker_client(self) -> None:
        # arrange
        builder = AppBuilder()
        mock_sm = SageMakerEndpointClientMock()
        # act
        builder.override_instances(sagemaker_client=mock_sm)
        # assert
        assert builder.sagemaker_client is mock_sm

    def test_override_resets_service(self) -> None:
        # arrange
        builder = AppBuilder()
        mock_yf = YFinanceClientMock()
        mock_sm = SageMakerEndpointClientMock()
        builder.override_instances(yfinance_client=mock_yf, sagemaker_client=mock_sm)
        # act
        service = builder.service
        # assert — service uses the overridden clients
        assert service.get_model_health() == "InService"

    def test_override_returns_builder_for_chaining(self) -> None:
        builder = AppBuilder()
        result = builder.override_instances(yfinance_client=YFinanceClientMock())
        assert result is builder


class TestAppBuilderFastApi:
    def test_fast_api_returns_fastapi_instance(self) -> None:
        from unittest.mock import MagicMock, patch
        from fastapi import FastAPI

        mock_cw = MagicMock()
        builder = AppBuilder().override_instances(
            yfinance_client=YFinanceClientMock(),
            sagemaker_client=SageMakerEndpointClientMock(),
            cloudwatch_client=mock_cw,
        )
        app = builder.fast_api
        assert isinstance(app, FastAPI)

    def test_fast_api_uses_boto3_when_no_override(self, mocker: MockerFixture) -> None:
        mock_boto3 = mocker.patch("AppBuilder.boto3")
        mock_cw = mock_boto3.client.return_value
        builder = AppBuilder().override_instances(
            yfinance_client=YFinanceClientMock(),
            sagemaker_client=SageMakerEndpointClientMock(),
        )
        builder.fast_api
        mock_boto3.client.assert_called_once_with("cloudwatch", region_name=builder.settings.aws_region)

    def test_fast_api_routes_registered(self) -> None:
        from unittest.mock import MagicMock
        from fastapi.testclient import TestClient

        builder = AppBuilder().override_instances(
            yfinance_client=YFinanceClientMock(),
            sagemaker_client=SageMakerEndpointClientMock(),
            cloudwatch_client=MagicMock(),
        )
        client = TestClient(builder.fast_api)
        assert client.get("/api/v1/health").status_code == 200
