from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
import json
from aiokafka import AIOKafkaProducer
import asyncio
import os
from datetime import datetime

# Import schemas and Redis feature store
from schemas import TransactionSchema
from consumers.feature_store import increment_user_velocity

app = FastAPI(
    title="VigilGuard Enterprise Gateway",
    description="Real-Time Cognitive Fraud Defense & Event-Driven Telemetry API",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Kafka/Redpanda Producer Setup
KAFKA_BROKER = os.getenv("KAFKA_BROKER", "localhost:29092")
producer = AIOKafkaProducer(bootstrap_servers=KAFKA_BROKER)

@app.on_event("startup")
async def startup_event():
    await producer.start()
    print("🟢 FastAPI Gateway connected to Redpanda Event Bus [transactions.raw].")

@app.on_event("shutdown")
async def shutdown_event():
    await producer.stop()

@app.get("/health", status_code=status.HTTP_200_OK)
async def health_check():
    return {"status": "healthy", "service": "vigilguard-gateway", "tier": "ingress"}

@app.post("/v1/transactions", status_code=status.HTTP_201_CREATED)
async def ingest_transaction(payload: TransactionSchema):
    """
    Ingests client transaction payloads, calculates real-time sliding window velocity via Redis,
    and publishes telemetry to Redpanda.
    """
    try:
        # Day 11 Feature Binding: Calculate rolling 5-minute velocity in Redis
        current_timestamp = datetime.utcnow().timestamp()
        velocity_count = increment_user_velocity(
            user_id=payload.user_id,
            timestamp=current_timestamp,
            window_seconds=300
        )

        # Convert Pydantic model to JSON string and back to dict (safely serializes datetimes)
        transaction_data = json.loads(payload.model_dump_json() if hasattr(payload, 'model_dump_json') else payload.json())
        
        # Enrich transaction dictionary with feature store metrics
        transaction_data["calculated_velocity_5m"] = velocity_count
        transaction_data["ingest_timestamp"] = datetime.utcnow().isoformat()

        # Publish raw event to Redpanda
        await producer.send_and_wait(
            "transactions.raw",
            json.dumps(transaction_data).encode("utf-8")
        )

        return {
            "status": "success",
            "message": "Transaction ingested and velocity computed successfully.",
            "transaction_id": payload.transaction_id,
            "user_id": payload.user_id,
            "current_velocity_5m": velocity_count
        }

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Pipeline ingestion failed: {str(e)}"
        )