"""Values derived from one vertical profile (freezing level, inversions, clouds, ...).

Every function takes plain arrays ordered from the ground up: heights in m above
mean sea level, pressures in hPa, temperatures in degC and cloud cover in %. They hold no state and never read the model.
"""

import numpy as np
from metpy.calc import ccl, lcl
from metpy.units import units

from app.models.sounding import (
    CloudLayer,
    IcingLayer,
    InversionLayer,
    ParcelLevels,
    ShearLayer,
)

# Model levels are tight near the ground, so a weaker rise is numerical noise, not an inversion.
MIN_INVERSION_STRENGTH = 0.5  # degC

# A model level counts as cloudy from this cover on.
CLOUDY_FRACTION = 50.0  # %

# Cloud droplets stay liquid below 0 degC and freeze on contact until about -20 degC.
ICING_TEMPERATURE_RANGE = (-20.0, 0.0)  # degC

# Aviation calls 0.01 1/s (10 m/s per km) significant wind shear.
SIGNIFICANT_SHEAR = 10.0  # m/s per km


def freezing_levels(z: np.ndarray, temperature: np.ndarray) -> list[float]:
    """Heights where the temperature crosses 0 degC, lowest first (linear between levels)."""
    z = np.asarray(z, dtype=float)
    t = np.asarray(temperature, dtype=float)

    levels: list[float] = []
    for i in range(len(z) - 1):
        t0, t1 = t[i], t[i + 1]
        if np.isnan(t0) or np.isnan(t1) or t0 == t1:
            continue
        if (t0 < 0 <= t1) or (t1 < 0 <= t0):
            levels.append(float(z[i] + (0.0 - t0) / (t1 - t0) * (z[i + 1] - z[i])))
    return levels


def inversions(
    z: np.ndarray,
    temperature: np.ndarray,
    min_strength: float = MIN_INVERSION_STRENGTH,
) -> list[InversionLayer]:
    """Layers where the temperature rises with height by at least `min_strength` degC."""
    z = np.asarray(z, dtype=float)
    t = np.asarray(temperature, dtype=float)

    layers: list[InversionLayer] = []
    start: int | None = None
    # The extra step past the last level closes a layer that reaches the top of the profile.
    for i in range(len(z)):
        rising = i < len(z) - 1 and t[i + 1] > t[i]
        if rising and start is None:
            start = i
        elif not rising and start is not None:
            strength = float(t[i] - t[start])
            if strength >= min_strength:
                layers.append(
                    InversionLayer(
                        base=float(z[start]),
                        top=float(z[i]),
                        strength=round(strength, 2),
                        surface_based=start == 0,
                    )
                )
            start = None
    return layers


def cloud_layers(
    z: np.ndarray,
    cloud_fraction: np.ndarray,
    threshold: float = CLOUDY_FRACTION,
) -> list[CloudLayer]:
    """Bands of consecutive levels whose cloud cover (%) reaches `threshold`.

    A layer's edges lie halfway to the neighbouring clear level, so a one-level cloud
    still has a thickness. At the ground or the top of the profile the edge is the level itself.
    """
    z = np.asarray(z, dtype=float)
    fraction = np.asarray(cloud_fraction, dtype=float)
    cloudy = np.nan_to_num(fraction, nan=0.0) >= threshold

    layers: list[CloudLayer] = []
    start: int | None = None
    for i in range(len(z) + 1):
        inside = i < len(z) and cloudy[i]
        if inside and start is None:
            start = i
        elif not inside and start is not None:
            last = i - 1
            base = z[start] if start == 0 else (z[start - 1] + z[start]) / 2
            top = z[last] if last == len(z) - 1 else (z[last] + z[last + 1]) / 2
            layers.append(
                CloudLayer(
                    base=float(base),
                    top=float(top),
                    max_fraction=round(float(np.max(fraction[start:i])), 1),
                    surface_based=start == 0,
                )
            )
            start = None
    return layers


def _height_at_pressure(
    z: np.ndarray, pressure: np.ndarray, target: float
) -> float | None:
    """Height of a pressure inside the profile (linear in ln p); None when it lies outside."""
    if not (np.min(pressure) <= target <= np.max(pressure)):
        return None
    # Pressure falls with height, np.interp needs increasing x.
    return float(np.interp(np.log(target), np.log(pressure)[::-1], z[::-1]))


def parcel_levels(
    z: np.ndarray,
    pressure: np.ndarray,
    temperature: np.ndarray,
    dew_point: np.ndarray,
) -> ParcelLevels:
    """LCL, CCL and convective temperature of the air at the lowest level.

    LCL: height where that air, lifted dry-adiabatically, becomes saturated.
    CCL: height where the profile's own dew point line meets the temperature curve,
    i.e. where cumulus would form from surface heating. The convective temperature
    (tcon) is the ground temperature that heating must reach for it to happen.
    """
    z = np.asarray(z, dtype=float)
    p = np.asarray(pressure, dtype=float)
    t = np.asarray(temperature, dtype=float)
    td = np.asarray(dew_point, dtype=float)
    if len(z) < 2 or np.isnan([p[0], t[0], td[0]]).any():
        return ParcelLevels()

    result = ParcelLevels()

    p_lcl, _ = lcl(p[0] * units.hPa, t[0] * units.degC, td[0] * units.degC)
    if np.isfinite(p_lcl.m):
        result.lcl = _height_at_pressure(z, p, float(p_lcl.m))

    try:
        p_ccl, _, t_con = ccl(p * units.hPa, t * units.degC, td * units.degC)
    except (ValueError, IndexError):
        return result
    if np.isfinite(p_ccl.m):
        result.ccl = _height_at_pressure(z, p, float(p_ccl.m))
        if result.ccl is not None and np.isfinite(t_con.m):
            result.convective_temperature = round(float(t_con.m), 1)
    return result


def icing_layers(
    z: np.ndarray,
    temperature: np.ndarray,
    cloud_fraction: np.ndarray,
    threshold: float = CLOUDY_FRACTION,
) -> list[IcingLayer]:
    """Cloud layers whose temperature lies in the supercooled range (-20 to 0 degC)."""
    t = np.asarray(temperature, dtype=float)
    cold, warm = ICING_TEMPERATURE_RANGE
    supercooled = (t >= cold) & (t <= warm)
    cover = np.where(supercooled, np.asarray(cloud_fraction, dtype=float), 0.0)
    return [
        IcingLayer(base=layer.base, top=layer.top)
        for layer in cloud_layers(z, cover, threshold)
    ]


def wind_shear_layers(
    z: np.ndarray,
    wind_speed: np.ndarray,
    wind_direction: np.ndarray,
    threshold: float = SIGNIFICANT_SHEAR,
) -> list[ShearLayer]:
    """Layers where the wind vector changes by at least `threshold` m/s per km of height.

    Speed (m/s) and direction (degrees the wind blows from) are turned into vector
    components first, so a pure change of direction counts as shear too.
    """
    z = np.asarray(z, dtype=float)
    speed = np.asarray(wind_speed, dtype=float)
    direction = np.radians(np.asarray(wind_direction, dtype=float))
    u = -speed * np.sin(direction)
    v = -speed * np.cos(direction)

    layers: list[ShearLayer] = []
    start: int | None = None
    peak = 0.0
    for i in range(len(z)):
        if i < len(z) - 1 and z[i + 1] > z[i]:
            shear = float(
                np.hypot(u[i + 1] - u[i], v[i + 1] - v[i]) / (z[i + 1] - z[i]) * 1000
            )
        else:
            shear = 0.0
        strong = bool(np.isfinite(shear) and shear >= threshold)
        if strong and start is None:
            start, peak = i, shear
        elif strong:
            peak = max(peak, shear)
        elif start is not None:
            layers.append(
                ShearLayer(base=float(z[start]), top=float(z[i]), shear=round(peak, 1))
            )
            start = None
    return layers
