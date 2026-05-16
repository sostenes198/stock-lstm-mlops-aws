from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class HyperParameters:
    units: int = 64
    layers: int = 2
    dropout: float = 0.2
    learning_rate: float = 0.001
    epochs: int = 50
    batch_size: int = 32
    lookback: int = 60
    horizon: int = 1

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> HyperParameters:
        """Parse from SageMaker training job args (values may be strings)."""
        return cls(
            units=int(d.get("units", 64)),
            layers=int(d.get("layers", 2)),
            dropout=float(d.get("dropout", 0.2)),
            learning_rate=float(d.get("learning_rate", 0.001)),
            epochs=int(d.get("epochs", 50)),
            batch_size=int(d.get("batch_size", 32)),
            lookback=int(d.get("lookback", 60)),
            horizon=int(d.get("horizon", 1)),
        )
