from __future__ import annotations

from collections.abc import AsyncGenerator
from unittest.mock import MagicMock

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

from AppBuilder import AppBuilder
from assets.fakers.StockPriceSeriesFaker import StockPriceSeriesFaker
from assets.mocks.ModelClientMock import ModelClientMock
from assets.mocks.YFinanceClientMock import YFinanceClientMock


@pytest.fixture
async def api_client() -> AsyncGenerator[AsyncClient, None]:
    series = StockPriceSeriesFaker.make()
    builder = AppBuilder().override_instances(
        yfinance_client=YFinanceClientMock(series=series),
        model_client=ModelClientMock(predicted_value=152.0, status="Loaded"),
        cloudwatch_client=MagicMock(),
    )
    app = builder.fast_api
    async with LifespanManager(app) as manager, AsyncClient(
        transport=ASGITransport(app=manager.app),
        base_url="http://test",
    ) as client:
        yield client
