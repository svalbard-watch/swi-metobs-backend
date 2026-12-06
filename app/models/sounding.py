from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel

from app.models.stations import StationPosition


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


class SoundingLevel(BaseModel):
    """One model level; None where the model gives no value."""

    z: float  # m above mean sea level
    pressure: Optional[float] = None  # hPa
    air_temperature: Optional[float] = None  # degC
    dew_point_temperature: Optional[float] = None  # degC
    relative_humidity: Optional[float] = None  # %
    wind_speed: Optional[float] = None  # m/s
    wind_direction: Optional[float] = None  # degrees the wind blows from
    cloud_fraction: Optional[float] = None  # %
    cloud_water: Optional[float] = None  # g/kg, liquid plus ice
    vertical_velocity: Optional[float] = None  # m/s, positive upward
    turbulent_kinetic_energy: Optional[float] = None  # m^2/s^2


class SoundingIndicators(BaseModel):
    """Values derived from one vertical profile, heights in m above mean sea level."""

    freezing_levels: List[float]
    inversions: List[InversionLayer]
    cloud_layers: List[CloudLayer]
    icing_layers: List[IcingLayer]
    wind_shear_layers: List[ShearLayer]
    parcel: ParcelLevels


class Sounding(BaseModel):
    """The vertical profile above a point at one forecast time, ground first."""

    id: str
    timestamp: datetime
    location: StationPosition
    levels: List[SoundingLevel]
    indicators: SoundingIndicators
