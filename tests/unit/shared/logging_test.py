from __future__ import annotations

import logging

from shared.logging import get_logger, setup_logging


class TestSetupLogging:
    def test_setup_logging_sets_info_level_by_default(self) -> None:
        # arrange / act
        setup_logging()
        # assert
        assert logging.getLogger().level == logging.INFO

    def test_setup_logging_accepts_debug_level(self) -> None:
        # arrange / act
        setup_logging("DEBUG")
        # assert
        assert logging.getLogger().level == logging.DEBUG

    def test_setup_logging_case_insensitive(self) -> None:
        # arrange / act
        setup_logging("warning")
        # assert
        assert logging.getLogger().level == logging.WARNING

    def test_setup_logging_falls_back_to_info_on_invalid_level(self) -> None:
        # arrange / act
        setup_logging("NOT_A_LEVEL")
        # assert
        assert logging.getLogger().level == logging.INFO


class TestGetLogger:
    def test_get_logger_returns_logger_with_correct_name(self) -> None:
        # arrange / act
        logger = get_logger("my.module")
        # assert
        assert isinstance(logger, logging.Logger)
        assert logger.name == "my.module"

    def test_get_logger_returns_same_instance(self) -> None:
        # arrange / act
        logger_a = get_logger("same.name")
        logger_b = get_logger("same.name")
        # assert
        assert logger_a is logger_b
