import numpy as np
import pytest
import xarray as xr

from app.utils.dataset_codec import decode_dataset, encode_dataset


def frame():
    hybrid = np.arange(1, 4)
    return xr.Dataset(
        {
            "air_temperature_ml": (
                "hybrid",
                np.array([270.0, 265.5, 260.25], dtype="float32"),
                {"units": "K", "valid": np.array([0.0, 400.0])},
            ),
            "surface_air_pressure": ((), np.float32(101300.0), {"units": "Pa"}),
        },
        coords={
            "hybrid": ("hybrid", hybrid, {"long_name": "level"}),
            "time": np.datetime64("2026-12-06T12:00:00"),
            "x": 1234.5,
        },
        attrs={"history": "read", "count": np.int64(3)},
    )


def test_round_trip_keeps_values_dtypes_coordinates_and_attributes():
    ds = frame()
    back = decode_dataset(encode_dataset(ds))

    xr.testing.assert_equal(ds, back)
    assert back["air_temperature_ml"].dtype == np.float32
    assert back["time"].values == np.datetime64("2026-12-06T12:00:00")
    assert back["air_temperature_ml"].attrs["units"] == "K"
    assert back["air_temperature_ml"].attrs["valid"] == [0.0, 400.0]
    assert back.attrs == {"history": "read", "count": 3}


def test_the_text_is_compact_and_plain_ascii():
    text = encode_dataset(frame())
    assert text.isascii()
    assert len(text) < 3000


def test_object_arrays_are_refused_instead_of_pickled():
    ds = xr.Dataset({"v": ("n", np.array([{"a": 1}, None], dtype=object))})
    with pytest.raises(ValueError):
        encode_dataset(ds)


@pytest.mark.parametrize("text", ["", "not base64 !", "aGVsbG8="])
def test_garbage_is_rejected(text):
    with pytest.raises(ValueError):
        decode_dataset(text)
