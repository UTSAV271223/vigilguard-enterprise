from pydantic import BaseModel, Field, field_validator
from datetime import datetime
from typing import Dict, Any

class TransactionPayload(BaseModel):
    transaction_id: str = Field(..., description="Unique transaction UUID")
    user_id: str = Field(..., description="Customer identifier")
    amount: float = Field(..., gt=0, description="Transaction amount in USD")
    currency: str = Field(default="USD", description="Currency code")
    merchant_id: str = Field(..., description="Merchant identifier")
    merchant_category: str = Field(..., description="Business category or MCC")
    timestamp: datetime = Field(default_factory=datetime.utcnow, description="UTC transaction timestamp")
    ip_address: str = Field(..., description="Client IPv4 or IPv6 address")
    user_agent: str = Field(..., description="Raw client browser user agent string")
    device_fingerprint: str = Field(..., description="Hashed unique device identifier")
    geolocation: Dict[str, Any] = Field(..., description="Metadata dictionary containing lat, lon, and country")

    @field_validator('amount')
    @classmethod
    def validate_amount(cls, v: float) -> float:
        if v > 1000000.0:
            raise ValueError("Transaction amount exceeds hard safety threshold.")
        return round(v, 2)