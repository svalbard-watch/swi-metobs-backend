"""Values derived from one vertical profile (freezing level, inversions, ...).

Every function takes plain arrays ordered from the ground up: heights in m above
mean sea level and temperatures in degC. They hold no state and never read the model.
"""

import numpy as np

from app.models.sounding import InversionLayer

# Model levels are tight near the ground, so a weaker rise is numerical noise, not an inversion.
MIN_INVERSION_STRENGTH = 0.5  # degC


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
