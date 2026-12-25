"""Response models."""

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

Symbol = Literal["BTC", "ETH", "SOL", "XRP", "ADA", "DOGE"]


class Price(BaseModel):
    """The price of one coin. The amount is serialized as a string to keep it exact."""

    symbol: Symbol
    currency: Literal["USD"] = "USD"
    price: Decimal
    source: str
    fetched_at: datetime


class Error(BaseModel):
    detail: str
