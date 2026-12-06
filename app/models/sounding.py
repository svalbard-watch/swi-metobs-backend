from typing import Optional

from pydantic import BaseModel


class InversionLayer(BaseModel):
    """A layer where the air gets warmer with height."""

    base: float  # m above mean sea level
    top: float  # m above mean sea level
    strength: float  # temperature rise across the layer, in degC
    surface_based: bool  # the layer starts at the lowest model level



class CloudLayer(BaseModel):
    """A band of cloudy model levels."""

    base: float  # m above mean sea level
    top: float  # m above mean sea level
    max_fraction: float  # largest cloud cover found in the layer, in %
    surface_based: bool  # the layer reaches the lowest model level (fog)


class ParcelLevels(BaseModel):
    """Where a rising parcel of near-surface air condenses; None when it never does."""

    lcl: Optional[float] = None  # lifting condensation level, m above mean sea level
    ccl: Optional[float] = None  # convective condensation level, m above mean sea level
    convective_temperature: Optional[float] = None  # tcon, degC


class IcingLayer(BaseModel):
    """Cloud of supercooled droplets, where aircraft, drones and masts can ice up."""

    base: float  # m above mean sea level
    top: float  # m above mean sea level


class ShearLayer(BaseModel):
    """A layer where the wind changes quickly with height (turbulence, gusts)."""

    base: float  # m above mean sea level
    top: float  # m above mean sea level
    shear: float  # wind vector change per kilometre, in m/s per km
