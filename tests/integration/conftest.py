from __future__ import annotations

from typing import AsyncGenerator
from unittest.mock import MagicMock

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

from AppBuilder import AppBuilder
from assets.fakers.StockPriceSeriesFaker import StockPriceSeriesFaker
from assets.mocks.SageMakerEndpointClientMock import SageMakerEndpointClientMock
from assets.mocks.YFinanceClientMock import YFinanceClientMock


@pytest.fixture
async def api_client() -> AsyncGenerator[AsyncClient, None]:
    series = StockPriceSeriesFaker.make()
    builder = AppBuilder().override_instances(
        yfinance_client=YFinanceClientMock(series=series),
        sagemaker_client=SageMakerEndpointClientMock(predicted_value=152.0, status="InService"),
        cloudwatch_client=MagicMock(),
    )
    app = builder.fast_api
    async with LifespanManager(app) as manager:
        async with AsyncClient(
            transport=ASGITransport(app=manager.app),
            base_url="http://test",
        ) as client:
            yield client
