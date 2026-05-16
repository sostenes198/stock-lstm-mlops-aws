from __future__ import annotations

from unittest.mock import MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.MetricsMiddleware import MetricsMiddleware


def _make_app(cloudwatch_client: object = None) -> FastAPI:
    app = FastAPI()
    app.add_middleware(MetricsMiddleware, cloudwatch_client=cloudwatch_client)

    @app.get("/ping")
    async def ping() -> dict[str, str]:
        return {"pong": "ok"}

    return app


class TestMetricsMiddleware:
    def test_request_passes_through_without_cw(self) -> None:
        client = TestClient(_make_app(cloudwatch_client=None))
        resp = client.get("/ping")
        assert resp.status_code == 200
        assert resp.json() == {"pong": "ok"}

    def test_publishes_metric_when_cw_provided(self) -> None:
        mock_cw = MagicMock()
        client = TestClient(_make_app(cloudwatch_client=mock_cw))
        client.get("/ping")
        mock_cw.put_metric_data.assert_called_once()
        call_kwargs = mock_cw.put_metric_data.call_args[1]
        assert call_kwargs["Namespace"] == "StockPredictionAPI"
        assert call_kwargs["MetricData"][0]["MetricName"] == "RequestDuration"

    def test_metric_dimensions_contain_path_method_status(self) -> None:
        mock_cw = MagicMock()
        client = TestClient(_make_app(cloudwatch_client=mock_cw))
        client.get("/ping")
        dimensions = {d["Name"]: d["Value"] for d in mock_cw.put_metric_data.call_args[1]["MetricData"][0]["Dimensions"]}
        assert dimensions["Path"] == "/ping"
        assert dimensions["Method"] == "GET"
        assert dimensions["StatusCode"] == "200"

    def test_cw_failure_does_not_break_response(self) -> None:
        mock_cw = MagicMock()
        mock_cw.put_metric_data.side_effect = RuntimeError("CW down")
        client = TestClient(_make_app(cloudwatch_client=mock_cw))
        resp = client.get("/ping")
        assert resp.status_code == 200

    def test_custom_namespace(self) -> None:
        mock_cw = MagicMock()
        app = FastAPI()
        app.add_middleware(MetricsMiddleware, cloudwatch_client=mock_cw, namespace="MyApp")

        @app.get("/x")
        async def x() -> dict[str, str]:
            return {}

        client = TestClient(app)
        client.get("/x")
        assert mock_cw.put_metric_data.call_args[1]["Namespace"] == "MyApp"
