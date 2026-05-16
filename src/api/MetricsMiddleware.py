from __future__ import annotations

import contextlib
import time
from typing import Any
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from shared.logging import get_logger

logger = get_logger(__name__)


class MetricsMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app: Any,
        cloudwatch_client: Any = None,
        namespace: str = "StockPredictionAPI",
    ) -> None:
        super().__init__(app)
        self._cw = cloudwatch_client
        self._namespace = namespace

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        start = time.monotonic()
        response = await call_next(request)
        duration_ms = (time.monotonic() - start) * 1000

        logger.info(
            "request completed method=%s path=%s status=%d duration_ms=%.1f",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )

        if self._cw is not None:
            with contextlib.suppress(Exception):
                self._cw.put_metric_data(
                    Namespace=self._namespace,
                    MetricData=[
                        {
                            "MetricName": "RequestDuration",
                            "Value": duration_ms,
                            "Unit": "Milliseconds",
                            "Dimensions": [
                                {"Name": "Path", "Value": request.url.path},
                                {"Name": "Method", "Value": request.method},
                                {"Name": "StatusCode", "Value": str(response.status_code)},
                            ],
                        }
                    ],
                )

        return response
