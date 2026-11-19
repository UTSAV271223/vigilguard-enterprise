import os

os.environ["OMP_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["VECLIB_MAXIMUM_THREADS"] = "1"
os.environ["NUMEXPR_NUM_THREADS"] = "1"

import asyncio
import json
import time
import traceback
from datetime import datetime, timedelta, timezone

from aiokafka import AIOKafkaProducer
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm

from consumers.feature_store import increment_user_velocity
from gateway.auth import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    MOCK_USERS_DB,
    create_access_token,
    get_current_user,
    verify_password,
)
from gateway.security import check_and_increment_adversarial_throttles
from ml.explainability import FraudExplainabilityService
from ml.scoring import FraudScoringEngine
from schemas import TransactionSchema

app = FastAPI(
    title="VigilGuard Enterprise Gateway",
    description="Real-Time Cognitive Fraud Defense & Event-Driven Telemetry API with JWT Security & Sub-35ms ML Inference",
    version="2.5.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

KAFKA_BROKER = os.getenv("KAFKA_BROKER", "localhost:29092")
producer = AIOKafkaProducer(bootstrap_servers=KAFKA_BROKER)

scoring_engine = None
explainability_service = None


@app.on_event("startup")
async def startup_event():
    global scoring_engine, explainability_service
    scoring_engine = FraudScoringEngine()
    explainability_service = FraudExplainabilityService()
    await producer.start()
    print("🟢 FastAPI Gateway connected to Redpanda Event Bus [transactions.raw] with JWT Token Hardening active.")


@app.on_event("shutdown")
async def shutdown_event():
    await producer.stop()


@app.get("/health", status_code=status.HTTP_200_OK)
async def health_check():
    return {"status": "healthy", "service": "vigilguard-gateway", "tier": "ingress-jwt-secured"}


@app.post("/v1/auth/token", status_code=status.HTTP_200_OK)
async def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends()):
    user = MOCK_USERS_DB.get(form_data.username)
    if not user or not verify_password(form_data.password, user["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user["username"], "role": user["role"]},
        expires_delta=access_token_expires,
    )
    return {"access_token": access_token, "token_type": "bearer"}


async def process_background_telemetry(transaction_data: dict):
    try:
        explanation = await asyncio.to_thread(explainability_service.explain_transaction, transaction_data)
        transaction_data["shap_explanation"] = explanation
        await producer.send("transactions.raw", json.dumps(transaction_data).encode("utf-8"))
    except Exception as exc:
        print(f"[!] Background telemetry processing error: {exc}")


async def quarantine_adversarial_probe(probe_record: dict):
    try:
        await producer.send("transactions.quarantine", json.dumps(probe_record).encode("utf-8"))
    except Exception as exc:
        print(f"[!] Quarantine routing error: {exc}")


@app.post("/v1/transactions", status_code=status.HTTP_201_CREATED)
async def ingest_transaction(
    payload: TransactionSchema,
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: dict = Depends(get_current_user),
):
    start_time = time.perf_counter()

    client_ip = payload.ip_address or (request.client.host if request.client else "0.0.0.0")
    device_fp = payload.device_fingerprint

    throttle_status = await check_and_increment_adversarial_throttles(
        ip_address=client_ip,
        device_fingerprint=device_fp,
    )

    if throttle_status["blocked"]:
        quarantine_event = {
            "transaction_id": payload.transaction_id,
            "user_id": payload.user_id,
            "ip_address": client_ip,
            "device_fingerprint": device_fp,
            "quarantine_reason": throttle_status["reason"],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        background_tasks.add_task(quarantine_adversarial_probe, quarantine_event)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "error": "ADVERSARIAL_RATE_LIMIT_EXCEEDED",
                "reason": throttle_status["reason"],
                "ip_velocity_1m": throttle_status["ip_velocity_1m"],
                "device_velocity_1m": throttle_status["device_velocity_1m"],
            },
        )

    try:
        current_timestamp = datetime.now(timezone.utc).timestamp()
        velocity_count = await increment_user_velocity(
            user_id=payload.user_id,
            timestamp=current_timestamp,
            window_seconds=300,
        )

        transaction_data = json.loads(
            payload.model_dump_json() if hasattr(payload, "model_dump_json") else payload.json()
        )
        transaction_data["user_velocity_5m"] = velocity_count
        transaction_data["calculated_velocity_5m"] = velocity_count
        transaction_data["ip_velocity_1m"] = throttle_status["ip_velocity_1m"]
        transaction_data["device_velocity_1m"] = throttle_status["device_velocity_1m"]
        transaction_data["ingested_by"] = current_user["username"]
        transaction_data["ingest_timestamp"] = datetime.now(timezone.utc).isoformat()

        score_result = await asyncio.to_thread(scoring_engine.evaluate_transaction, transaction_data)
        transaction_data["risk_evaluation"] = score_result

        background_tasks.add_task(process_background_telemetry, transaction_data)
        latency_ms = (time.perf_counter() - start_time) * 1000

        return {
            "status": "success",
            "message": "Transaction evaluated securely under JWT bearer authentication.",
            "transaction_id": payload.transaction_id,
            "user_id": payload.user_id,
            "authenticated_client": current_user["username"],
            "current_velocity_5m": velocity_count,
            "ip_velocity_1m": throttle_status["ip_velocity_1m"],
            "device_velocity_1m": throttle_status["device_velocity_1m"],
            "latency_ms": round(latency_ms, 2),
            "evaluation": score_result,
        }
    except HTTPException:
        raise
    except Exception as exc:
        print(f"[!] /v1/transactions ingestion error: {exc}")
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Pipeline ingestion failed: {str(exc)}",
        )