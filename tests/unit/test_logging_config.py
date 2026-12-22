import sys

import pandas as pd
import pytest
import xarray as xr
from loguru import logger

from app.utils.logging_config import configure_logging
from app.utils.timeseries_formater import format_xarray_to_timeseries


@pytest.fixture(autouse=True)
def restore_loguru():
    yield
    logger.remove()
    logger.add(sys.stderr)


def small_dataset():
    return xr.Dataset(
        {"temperature": (["time"], [15.0, 16.0, 17.0])},
        coords={
            "time": pd.date_range("2023-01-01", periods=3, freq="h"),
            "latitude": 78.0,
            "longitude": 15.0,
        },
    )


def test_logs_from_info_up_when_log_level_is_unset(monkeypatch):
    monkeypatch.delenv("LOG_LEVEL", raising=False)
    assert configure_logging() == "INFO"


def test_reads_the_level_from_log_level(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", " debug ")
    assert configure_logging() == "DEBUG"


def test_falls_back_to_info_and_warns_on_an_unknown_level(monkeypatch, capsys):
    monkeypatch.setenv("LOG_LEVEL", "LOUD")
    assert configure_logging() == "INFO"
    assert "Unknown LOG_LEVEL 'LOUD'" in capsys.readouterr().err


def test_formatting_a_timeseries_writes_no_debug_line_at_info(capsys):
    configure_logging("INFO")
    format_xarray_to_timeseries(small_dataset(), station_id="s")
    assert "DEBUG" not in capsys.readouterr().err


def test_formatting_a_timeseries_writes_debug_lines_at_debug(capsys):
    configure_logging("DEBUG")
    format_xarray_to_timeseries(small_dataset(), station_id="s")
    assert "DEBUG" in capsys.readouterr().err
