from __future__ import annotations

import boto3
from typing import Any, cast

from integrations.SageMakerEndpointClient import SageMakerEndpointClient
from integrations.YFinanceClient import YFinanceClient
from services.StockPredictionService import StockPredictionService
from settings import Settings

class AppBuilder:
    def __init__(self) -> None:
        self._overrides: dict[str, Any] = {}
        self._settings: Settings | None = None
        self._yfinance_client: YFinanceClient | None = None
        self._sagemaker_client: SageMakerEndpointClient | None = None
        self._service: StockPredictionService | None = None

    def override_instances(self, **kwargs: Any) -> AppBuilder:
        self._overrides = dict(kwargs)
        self._yfinance_client = None
        self._sagemaker_client = None
        self._service = None
        return self

    @property
    def settings(self) -> Settings:
        if self._settings is None:
            self._settings = Settings()
        return self._settings

    @property
    def yfinance_client(self) -> YFinanceClient:
        if "yfinance_client" in self._overrides:
            return cast(YFinanceClient, self._overrides["yfinance_client"])
        if self._yfinance_client is None:
            self._yfinance_client = YFinanceClient()
        return self._yfinance_client

    @property
    def sagemaker_client(self) -> SageMakerEndpointClient:
        if "sagemaker_client" in self._overrides:
            return cast(SageMakerEndpointClient, self._overrides["sagemaker_client"])
        if self._sagemaker_client is None:
            self._sagemaker_client = SageMakerEndpointClient(self.settings)
        return self._sagemaker_client

    @property
    def service(self) -> StockPredictionService:
        if self._service is None:
            self._service = StockPredictionService(
                yfinance_client=self.yfinance_client,
                sagemaker_client=self.sagemaker_client,
                lookback=self.settings.lookback,
            )
        return self._service

    @property
    def fast_api(self) -> Any:
        from fastapi import FastAPI

        from api.MetricsMiddleware import MetricsMiddleware
        from api.errors import register_handlers
        from api.routes import create_router

        app = FastAPI(title="Stock Prediction API", version="1.0.0")

        cw_client: Any
        if "cloudwatch_client" in self._overrides:
            cw_client = self._overrides["cloudwatch_client"]
        else:
            cw_client = boto3.client("cloudwatch", region_name=self.settings.aws_region)

        app.add_middleware(MetricsMiddleware, cloudwatch_client=cw_client)
        app.include_router(create_router(self), prefix="/api/v1")
        register_handlers(app)
        return app
