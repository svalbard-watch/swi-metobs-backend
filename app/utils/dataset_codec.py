"""Compact text form of a small xarray Dataset, for the shared cache.

The cache stores strings (Redis runs with decoded responses), and pickle is avoided on
purpose: a cache entry must never be able to run code when it is read. A dataset becomes a
compressed .npz (plain numeric arrays, no object dtype) plus a JSON header for dimensions
and attributes, base64-encoded.
"""

import base64
import io
import json

import numpy as np
import xarray as xr

_HEADER = "__header__"


def _jsonable(value):
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    return value


def encode_dataset(ds: xr.Dataset) -> str:
    """Serialise a loaded dataset. Raises ValueError for data that needs pickle."""
    arrays, variables = {}, {}
    for kind, items in (("coord", ds.coords), ("data", ds.data_vars)):
        for name, var in items.items():
            values = np.asarray(var.values)
            if values.dtype.hasobject:
                raise ValueError(f"Variable {name!r} has an object dtype")
            arrays[f"v{len(variables)}"] = values
            variables[str(name)] = {
                "key": f"v{len(variables)}",
                "kind": kind,
                "dims": list(var.dims),
                "attrs": _jsonable(var.attrs),
            }
    header = {"variables": variables, "attrs": _jsonable(ds.attrs)}
    buffer = io.BytesIO()
    np.savez_compressed(
        buffer,
        **{_HEADER: np.frombuffer(json.dumps(header).encode(), dtype=np.uint8)},
        **arrays,
    )
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def decode_dataset(text: str) -> xr.Dataset:
    """Inverse of encode_dataset. Raises ValueError on anything that is not its output."""
    try:
        with np.load(io.BytesIO(base64.b64decode(text)), allow_pickle=False) as archive:
            header = json.loads(archive[_HEADER].tobytes().decode())
            coords, data = {}, {}
            for name, spec in header["variables"].items():
                var = xr.Variable(
                    spec["dims"], archive[spec["key"]], attrs=spec["attrs"]
                )
                (coords if spec["kind"] == "coord" else data)[name] = var
        return xr.Dataset(data, coords=coords, attrs=header["attrs"])
    except Exception as error:
        raise ValueError(f"Not a valid encoded dataset: {error}") from error
