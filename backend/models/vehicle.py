"""Vehicle schema — a pydantic model validates itself on instantiation."""
from typing import Optional

from pydantic import BaseModel


class Vehicle(BaseModel):
    # Required fields — Vehicle(**data) raises pydantic.ValidationError if any are missing
    # or the wrong type, so callers never need to hand-check these.
    make: str
    model: str
    year: int
    mileage: int
    # Optional fields default to None when omitted from the input dict.
    vin: Optional[str] = None
    nickname: Optional[str] = None
