"""Response models."""

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

Symbol = Literal["BTC", "ETH", "SOL"]


class Price(BaseModel):
    """The price of one bitcoin. The amount is serialized as a string to keep it exact."""

    symbol: Literal["BTC"] = "BTC"
    currency: Literal["USD"] = "USD"
    price: Decimal
    source: str
    fetched_at: datetime


class Error(BaseModel):
    detail: str
