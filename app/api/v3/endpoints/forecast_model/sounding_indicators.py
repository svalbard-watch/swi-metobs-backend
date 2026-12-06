"""Values derived from one vertical profile (freezing level, inversions, clouds, ...).

Every function takes plain arrays ordered from the ground up: heights in m above
mean sea level, temperatures in degC and cloud cover in %. They hold no state and never read the model.
"""

import numpy as np

from app.models.sounding import CloudLayer, InversionLayer

# Model levels are tight near the ground, so a weaker rise is numerical noise, not an inversion.
MIN_INVERSION_STRENGTH = 0.5  # degC

# A model level counts as cloudy from this cover on.
CLOUDY_FRACTION = 50.0  # %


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
