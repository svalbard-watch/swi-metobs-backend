from pydantic import BaseModel


class InversionLayer(BaseModel):
    """A layer where the air gets warmer with height."""

    base: float  # m above mean sea level
    top: float  # m above mean sea level
    strength: float  # temperature rise across the layer, in degC
    surface_based: bool  # the layer starts at the lowest model level

