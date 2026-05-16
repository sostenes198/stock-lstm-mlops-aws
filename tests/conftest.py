from __future__ import annotations

import pathlib

import pytest
from _pytest.config import Config
from _pytest.nodes import Item

UNIT_DIR: pathlib.Path = pathlib.Path(__file__).parent / "unit"
INTEGRATION_DIR: pathlib.Path = pathlib.Path(__file__).parent / "integration"


@pytest.hookimpl()
def pytest_collection_modifyitems(config: Config, items: list[Item]) -> None:
    for item in items:
        path: pathlib.Path = pathlib.Path(str(item.fspath))
        if UNIT_DIR in path.parents:
            item.add_marker(pytest.mark.unit)
        elif INTEGRATION_DIR in path.parents:
            item.add_marker(pytest.mark.integration)
