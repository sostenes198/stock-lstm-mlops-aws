from __future__ import annotations

import pytest

from ml.hyperparameters import HyperParameters


class TestHyperParametersDefaults:
    def test_default_values(self) -> None:
        hp = HyperParameters()
        assert hp.units == 64
        assert hp.layers == 2
        assert hp.dropout == 0.2
        assert hp.learning_rate == 0.001
        assert hp.epochs == 50
        assert hp.batch_size == 32
        assert hp.lookback == 60
        assert hp.horizon == 1


class TestHyperParametersFromDict:
    def test_parses_all_fields(self) -> None:
        d = {
            "units": "128",
            "layers": "3",
            "dropout": "0.3",
            "learning_rate": "0.01",
            "epochs": "100",
            "batch_size": "64",
            "lookback": "30",
            "horizon": "5",
        }
        hp = HyperParameters.from_dict(d)
        assert hp.units == 128
        assert hp.layers == 3
        assert hp.dropout == pytest.approx(0.3)
        assert hp.learning_rate == pytest.approx(0.01)
        assert hp.epochs == 100
        assert hp.batch_size == 64
        assert hp.lookback == 30
        assert hp.horizon == 5

    def test_uses_defaults_for_missing_keys(self) -> None:
        hp = HyperParameters.from_dict({})
        assert hp.units == 64
        assert hp.layers == 2
        assert hp.dropout == pytest.approx(0.2)
        assert hp.learning_rate == pytest.approx(0.001)
        assert hp.epochs == 50
        assert hp.batch_size == 32
        assert hp.lookback == 60
        assert hp.horizon == 1

    def test_partial_override(self) -> None:
        hp = HyperParameters.from_dict({"units": "256", "epochs": "10"})
        assert hp.units == 256
        assert hp.epochs == 10
        assert hp.layers == 2
