from datetime import datetime
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field, field_validator

class Geolocation(BaseModel):
    lat: float = Field(..., ge=-90.0, le=90.0, description="Latitude between -90 and 90")
    lon: float = Field(..., ge=-180.0, le=180.0, description="Longitude between -180 and 180")
    country: str = Field(..., min_length=2, max_length=3, description="ISO country code")

class TransactionSchema(BaseModel):
    transaction_id: str = Field(..., min_length=5, description="Unique transaction identifier")
    user_id: str = Field(..., min_length=3, description="User identifier")
    amount: float = Field(..., gt=0.0, description="Transaction amount must be strictly greater than 0")
    currency: str = Field(default="USD", min_length=3, max_length=3)
    merchant_id: str = Field(..., description="Merchant identifier")
    merchant_category: str = Field(..., description="Category of the merchant")
    timestamp: datetime = Field(..., description="ISO timestamp of the transaction")
    ip_address: str = Field(..., description="Client IP address")
    user_agent: str = Field(..., description="Client user agent string")
    device_fingerprint: str = Field(..., description="Unique device fingerprint hash")
    geolocation: Geolocation

    @field_validator('amount')
    @classmethod
    def validate_amount_ceiling(cls, v: float) -> float:
        if v > 100000.0:
            raise ValueError("Transaction amount exceeds absolute enterprise threshold ceiling ($100,000)")
        return v

class QuarantinedPayloadSchema(BaseModel):
    raw_payload: Dict[str, Any]
    error_message: str
    quarantined_at: datetime = Field(default_factory=datetime.utcnow)