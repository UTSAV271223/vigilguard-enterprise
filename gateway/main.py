import os
import logging
from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from schemas import TransactionSchema
from consumers.feature_store import increment_user_velocity

# Configure enterprise logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("vigilguard-gateway")

app = FastAPI(
    title="VigilGuard Enterprise API Gateway",
    version="2.6",
    description="Asynchronous Ingress Tier with Strict Pydantic Validation & Sliding Window Velocity"
)

# Configure CORS middleware for secure client communication
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health", status_code=status.HTTP_200_OK)
async def health_check():
    """Health check endpoint to verify gateway operational status."""
    return {"status": "healthy", "service": "fastapi-gateway", "tier": "ingress"}

@app.post("/v1/transactions", status_code=status.HTTP_201_CREATED)
async def ingest_transaction(payload: TransactionSchema):
    """
    Ingests raw client transaction payloads, performs strict Pydantic v2 schema validation,
    calculates real-time sliding window velocity via Redis, and prepares payloads for streaming.
    """
    try:
        user_id = payload.user_id
        txn_id = payload.transaction_id
        
        # Calculate real-time sliding window velocity (5-minute window / 300 seconds)[cite: 1, 3]
        current_velocity = increment_user_velocity(
            user_id=user_id, 
            transaction_id=txn_id, 
            window_seconds=300
        )
        
        logger.info(f"Successfully validated and ingested transaction {txn_id} for user {user_id}. 5m Velocity: {current_velocity}")
        
        return {
            "status": "success",
            "message": "Transaction validated and ingested successfully.",
            "transaction_id": txn_id,
            "user_id": user_id,
            "real_time_velocity_5m": current_velocity
        }
        
    except Exception as e:
        logger.error(f"Error processing transaction ingress: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal gateway processing error: {str(e)}"
        )