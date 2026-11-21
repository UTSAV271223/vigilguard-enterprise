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
from pathlib import Path

import psycopg2
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, Field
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
OVERRIDE_LOG_PATH = Path("ml/data/analyst_overrides.jsonl")

scoring_engine = None
explainability_service = None


class AnalystOverrideRequest(BaseModel):
    transaction_id: str = Field(..., min_length=1)
    new_decision: str = Field(..., pattern="^(APPROVE|REVIEW|BLOCK)$")
    analyst_label: int = Field(..., ge=0, le=1)
    reason: str = Field(default="Investigator manual override", max_length=300)


def _get_pg_conn():
    return psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname=os.getenv("POSTGRES_DB", "vigilguard"),
        user=os.getenv("POSTGRES_USER", "vigilguard"),
        password=os.getenv("POSTGRES_PASSWORD", "vigilguard123"),
    )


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


@app.get("/v1/analyst/overview", status_code=status.HTTP_200_OK)
async def get_analyst_overview(current_user: dict = Depends(get_current_user)):
    def _query():
        conn = _get_pg_conn()
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT
                        COUNT(*) AS total_transactions,
                        COUNT(*) FILTER (WHERE decision = 'BLOCK') AS blocked_count,
                        COUNT(*) FILTER (WHERE decision = 'REVIEW') AS review_count,
                        COUNT(*) FILTER (WHERE decision = 'APPROVE') AS approved_count,
                        COALESCE(SUM(amount) FILTER (WHERE decision = 'BLOCK'), 0)::float AS prevented_fraud_volume
                    FROM transactions;
                    """
                )
                kpis = dict(cur.fetchone() or {})

                cur.execute(
                    """
                    SELECT model_id, version, auc_roc, psi_score, is_active, trained_at
                    FROM model_registry
                    ORDER BY is_active DESC, trained_at DESC
                    LIMIT 3;
                    """
                )
                models = [dict(r) for r in cur.fetchall()]

                cur.execute(
                    """
                    SELECT log_id, transaction_id, event_type, payload, created_at
                    FROM audit_logs
                    ORDER BY created_at DESC
                    LIMIT 15;
                    """
                )
                audits = [dict(r) for r in cur.fetchall()]

                return {"kpis": kpis, "models": models, "audits": audits}
        finally:
            conn.close()

    try:
        data = await asyncio.to_thread(_query)
        return {"status": "ok", "analyst": current_user["username"], **data}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to load analyst overview: {str(exc)}")


@app.get("/v1/analyst/transactions", status_code=status.HTTP_200_OK)
async def get_recent_transactions(
    limit: int = 50,
    decision: str | None = None,
    current_user: dict = Depends(get_current_user),
):
    def _query():
        conn = _get_pg_conn()
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                if decision and decision in {"APPROVE", "REVIEW", "BLOCK"}:
                    cur.execute(
                        """
                        SELECT transaction_id, user_id, amount::float AS amount, currency,
                               merchant_id, merchant_category, ip_address, device_fingerprint,
                               country, risk_score::float AS risk_score, decision, timestamp, created_at
                        FROM transactions
                        WHERE decision = %s
                        ORDER BY created_at DESC
                        LIMIT %s;
                        """,
                        (decision, limit),
                    )
                else:
                    cur.execute(
                        """
                        SELECT transaction_id, user_id, amount::float AS amount, currency,
                               merchant_id, merchant_category, ip_address, device_fingerprint,
                               country, risk_score::float AS risk_score, decision, timestamp, created_at
                        FROM transactions
                        ORDER BY created_at DESC
                        LIMIT %s;
                        """,
                        (limit,),
                    )
                return [dict(r) for r in cur.fetchall()]
        finally:
            conn.close()

    try:
        rows = await asyncio.to_thread(_query)
        return {"status": "ok", "count": len(rows), "transactions": rows}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to query transactions: {str(exc)}")


@app.post("/v1/analyst/override", status_code=status.HTTP_200_OK)
async def submit_analyst_override(
    body: AnalystOverrideRequest,
    current_user: dict = Depends(get_current_user),
):
    def _persist_override():
        conn = _get_pg_conn()
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT transaction_id, user_id, amount::float AS amount, currency,
                           merchant_id, merchant_category, ip_address, device_fingerprint,
                           country, risk_score::float AS risk_score, decision
                    FROM transactions
                    WHERE transaction_id = %s;
                    """,
                    (body.transaction_id,),
                )
                tx = cur.fetchone()
                if not tx:
                    return None

                previous_decision = tx["decision"]

                cur.execute(
                    """
                    UPDATE transactions
                    SET decision = %s
                    WHERE transaction_id = %s;
                    """,
                    (body.new_decision, body.transaction_id),
                )

                audit_payload = {
                    "previous_decision": previous_decision,
                    "new_decision": body.new_decision,
                    "analyst_label": body.analyst_label,
                    "reason": body.reason,
                    "override_by": current_user["username"],
                    "amount": tx["amount"],
                    "risk_score": tx["risk_score"],
                }

                cur.execute(
                    """
                    INSERT INTO audit_logs (transaction_id, event_type, payload)
                    VALUES (%s, %s, %s::jsonb)
                    RETURNING log_id, created_at;
                    """,
                    (body.transaction_id, "ANALYST_OVERRIDE", json.dumps(audit_payload)),
                )
                audit_row = dict(cur.fetchone())

                conn.commit()

                OVERRIDE_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
                feedback_record = {
                    "transaction_id": body.transaction_id,
                    "user_id": tx["user_id"],
                    "amount": tx["amount"],
                    "currency": tx["currency"],
                    "merchant_id": tx["merchant_id"],
                    "merchant_category": tx["merchant_category"],
                    "ip_address": tx["ip_address"],
                    "device_fingerprint": tx["device_fingerprint"],
                    "country": tx["country"],
                    "model_risk_score": tx["risk_score"],
                    "previous_decision": previous_decision,
                    "analyst_decision": body.new_decision,
                    "label": body.analyst_label,
                    "reason": body.reason,
                    "reviewed_by": current_user["username"],
                    "reviewed_at": datetime.now(timezone.utc).isoformat(),
                }
                with OVERRIDE_LOG_PATH.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(feedback_record) + "\n")

                return {
                    "transaction_id": body.transaction_id,
                    "previous_decision": previous_decision,
                    "new_decision": body.new_decision,
                    "analyst_label": body.analyst_label,
                    "log_id": str(audit_row["log_id"]),
                    "feedback_file": str(OVERRIDE_LOG_PATH),
                }
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    try:
        result = await asyncio.to_thread(_persist_override)
        if not result:
            raise HTTPException(status_code=404, detail="Transaction not found")
        return {"status": "ok", **result}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to record override: {str(exc)}")