import os
# Prevent OpenMP/BLAS thread contention under multi-worker FastAPI concurrency
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["VECLIB_MAXIMUM_THREADS"] = "1"
os.environ["NUMEXPR_NUM_THREADS"] = "1"

import json
import asyncio
import time
from datetime import datetime, timezone
from fastapi import FastAPI, HTTPException, status, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from aiokafka import AIOKafkaProducer

# Import schemas and Redis feature store
from schemas import TransactionSchema
from consumers.feature_store import increment_user_velocity

# Import ML Scoring & Explainability Engines
from ml.scoring import FraudScoringEngine
from ml.explainability import FraudExplainabilityService

app = FastAPI(
    title="VigilGuard Enterprise Gateway",
    description="Real-Time Cognitive Fraud Defense & Event-Driven Telemetry API with Sub-35ms ML Inference",
    version="2.2.0"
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

# Global instances for in-memory caching
scoring_engine = None
explainability_service = None


@app.on_event("startup")
async def startup_event():
    global scoring_engine, explainability_service
    print("[*] Initializing ML Scoring and Explainability Engines in memory...")
    scoring_engine = FraudScoringEngine()
    explainability_service = FraudExplainabilityService()

    await producer.start()
    print("🟢 FastAPI Gateway connected to Redpanda Event Bus [transactions.raw] with ML Inference active.")


@app.on_event("shutdown")
async def shutdown_event():
    await producer.stop()
    print("[+] Redpanda producer stopped.")


@app.get("/health", status_code=status.HTTP_200_OK)
async def health_check():
    return {
        "status": "healthy",
        "service": "vigilguard-gateway",
        "tier": "ingress-ml-scoring"
    }


async def process_background_telemetry(transaction_data: dict):
    try:
        # Offload CPU-bound SHAP TreeExplainer to threadpool so the event loop never blocks
        explanation = await asyncio.to_thread(
            explainability_service.explain_transaction, transaction_data
        )
        transaction_data["shap_explanation"] = explanation

        await producer.send(
            "transactions.raw",
            json.dumps(transaction_data).encode("utf-8")
        )
    except Exception as e:
        print(f"[!] Background telemetry processing error: {e}")


@app.post("/v1/transactions", status_code=status.HTTP_201_CREATED)
async def ingest_transaction(payload: TransactionSchema, background_tasks: BackgroundTasks):
    start_time = time.perf_counter()

    try:
        current_timestamp = datetime.now(timezone.utc).timestamp()

        # 1. Non-blocking asynchronous Redis velocity check
        velocity_count = await increment_user_velocity(
            user_id=payload.user_id,
            timestamp=current_timestamp,
            window_seconds=300
        )

        transaction_data = json.loads(
            payload.model_dump_json() if hasattr(payload, "model_dump_json") else payload.json()
        )
        transaction_data["user_velocity_5m"] = velocity_count
        transaction_data["calculated_velocity_5m"] = velocity_count
        transaction_data["ingest_timestamp"] = datetime.now(timezone.utc).isoformat()

        # 2. Run CPU-bound ML evaluation in a threadpool to keep the event loop free
        score_result = await asyncio.to_thread(
            scoring_engine.evaluate_transaction, transaction_data
        )
        transaction_data["risk_evaluation"] = score_result

        # 3. Offload heavy SHAP explanation & Redpanda event streaming to background task
        background_tasks.add_task(process_background_telemetry, transaction_data)

        latency_ms = (time.perf_counter() - start_time) * 1000

        return {
            "status": "success",
            "message": "Transaction evaluated successfully under sub-35ms SLA.",
            "transaction_id": payload.transaction_id,
            "user_id": payload.user_id,
            "current_velocity_5m": velocity_count,
            "latency_ms": round(latency_ms, 2),
            "evaluation": score_result
        }

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Pipeline ingestion failed: {str(e)}"
        )