from __future__ import annotations

import os
import pathlib
from unittest.mock import MagicMock

import pytest
from pytest_mock import MockerFixture

from scripts.run_local_pipeline import _upload_to_s3, main


class TestMain:
    def _patch_ml(self, mocker: MockerFixture) -> tuple[MagicMock, MagicMock, MagicMock]:
        preprocess = mocker.patch("ml.preprocess.run_preprocess")
        train = mocker.patch("ml.train.run_train")
        evaluate = mocker.patch("ml.evaluate.run_evaluate", return_value={"mae": 0.1, "rmse": 0.2, "mape": 1.5})
        return preprocess, train, evaluate

    def test_runs_all_three_steps(self, mocker: MockerFixture) -> None:
        mocker.patch("sys.argv", ["prog"])
        preprocess, train, evaluate = self._patch_ml(mocker)
        main()
        preprocess.assert_called_once()
        train.assert_called_once()
        evaluate.assert_called_once()

    def test_passes_ticker_and_dates_to_preprocess(self, mocker: MockerFixture) -> None:
        mocker.patch("sys.argv", [
            "prog",
            "--ticker", "VALE3.SA",
            "--start", "2020-01-01",
            "--end", "2023-12-31",
            "--lookback", "30",
            "--horizon", "2",
        ])
        preprocess, _, __ = self._patch_ml(mocker)
        main()
        call_kwargs = preprocess.call_args.kwargs
        assert call_kwargs["ticker"] == "VALE3.SA"
        assert call_kwargs["start"] == "2020-01-01"
        assert call_kwargs["end"] == "2023-12-31"
        assert call_kwargs["lookback"] == 30
        assert call_kwargs["horizon"] == 2

    def test_model_dir_uses_version(self, mocker: MockerFixture) -> None:
        mocker.patch("sys.argv", ["prog", "--version", "v42"])
        _, train, __ = self._patch_ml(mocker)
        main()
        assert train.call_args.kwargs["model_dir"] == os.path.join("models", "v42")

    def test_upload_flag_triggers_s3_upload(self, mocker: MockerFixture) -> None:
        mocker.patch("sys.argv", ["prog", "--upload", "--bucket", "my-bucket", "--version", "v1"])
        self._patch_ml(mocker)
        mock_upload = mocker.patch("scripts.run_local_pipeline._upload_to_s3")
        main()
        mock_upload.assert_called_once_with(
            model_dir=os.path.join("models", "v1"),
            bucket="my-bucket",
            version="v1",
        )

    def test_upload_without_bucket_exits_with_error(self, mocker: MockerFixture) -> None:
        mocker.patch("sys.argv", ["prog", "--upload"])
        self._patch_ml(mocker)
        with pytest.raises(SystemExit) as exc_info:
            main()
        assert exc_info.value.code == 1

    def test_no_upload_flag_skips_s3(self, mocker: MockerFixture) -> None:
        mocker.patch("sys.argv", ["prog"])
        self._patch_ml(mocker)
        mock_upload = mocker.patch("scripts.run_local_pipeline._upload_to_s3")
        main()
        mock_upload.assert_not_called()


class TestUploadToS3:
    def test_uploads_all_files_in_model_dir(self, mocker: MockerFixture, tmp_path: pathlib.Path) -> None:
        (tmp_path / "model.keras").write_text("fake")
        (tmp_path / "scaler.joblib").write_text("fake")
        mock_s3 = MagicMock()
        mocker.patch("boto3.client", return_value=mock_s3)

        _upload_to_s3(model_dir=str(tmp_path), bucket="my-bucket", version="v1")

        assert mock_s3.upload_file.call_count == 2
        uploaded_keys = {c.args[2] for c in mock_s3.upload_file.call_args_list}
        assert "v1/model.keras" in uploaded_keys or any("model.keras" in k for k in uploaded_keys)

    def test_skips_directories_inside_model_dir(self, mocker: MockerFixture, tmp_path: pathlib.Path) -> None:
        (tmp_path / "model.keras").write_text("fake")
        (tmp_path / "subdir").mkdir()
        mock_s3 = MagicMock()
        mocker.patch("boto3.client", return_value=mock_s3)

        _upload_to_s3(model_dir=str(tmp_path), bucket="my-bucket", version="v1")

        assert mock_s3.upload_file.call_count == 1
