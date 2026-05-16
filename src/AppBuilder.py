from __future__ import annotations

import boto3
from typing import Any, cast

from integrations.ModelClient import ModelClient
from integrations.YFinanceClient import YFinanceClient
from services.StockPredictionService import StockPredictionService
from settings import Settings


class AppBuilder:
    def __init__(self) -> None:
        self._overrides: dict[str, Any] = {}
        self._settings: Settings | None = None
        self._yfinance_client: YFinanceClient | None = None
        self._model_client: ModelClient | None = None
        self._service: StockPredictionService | None = None

    def override_instances(self, **kwargs: Any) -> AppBuilder:
        self._overrides = dict(kwargs)
        self._yfinance_client = None
        self._model_client = None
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
    def model_client(self) -> ModelClient:
        if "model_client" in self._overrides:
            return cast(ModelClient, self._overrides["model_client"])
        if self._model_client is None:
            self._model_client = ModelClient(self.settings)
        return self._model_client

    @property
    def service(self) -> StockPredictionService:
        if self._service is None:
            self._service = StockPredictionService(
                yfinance_client=self.yfinance_client,
                model_client=self.model_client,
                settings=self.settings,
                lookback=self.settings.lookback,
            )
        return self._service

    @property
    def fast_api(self) -> Any:
        from contextlib import asynccontextmanager  # noqa: PLC0415

        from fastapi import FastAPI  # noqa: PLC0415

        from api.MetricsMiddleware import MetricsMiddleware  # noqa: PLC0415
        from api.errors import register_handlers  # noqa: PLC0415
        from api.routes import create_router  # noqa: PLC0415

        builder = self

        @asynccontextmanager
        async def lifespan(_: FastAPI) -> Any:
            builder.model_client  # noqa: B018 — eagerly loads model before accepting traffic
            yield

        app = FastAPI(title="Stock Prediction API", version="1.0.0", lifespan=lifespan)

        cw_client: Any
        if "cloudwatch_client" in self._overrides:
            cw_client = self._overrides["cloudwatch_client"]
        elif self.settings.model_backend == "s3":
            cw_client = boto3.client("cloudwatch", region_name=self.settings.aws_region)
        else:
            cw_client = None  # local dev — CloudWatch metrics skipped

        app.add_middleware(MetricsMiddleware, cloudwatch_client=cw_client)
        app.include_router(create_router(self), prefix="/api/v1")
        register_handlers(app)
        return app
