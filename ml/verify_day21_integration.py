import os
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"

import asyncio
import time
import uuid
import joblib
import httpx
import psycopg2
from datetime import datetime, timezone
from dotenv import load_dotenv

from ml.scoring import FraudScoringEngine
from ml.explainability import FraudExplainabilityService

load_dotenv()

API_URL = "http://localhost:8001/v1/transactions"
HEALTH_URL = "http://localhost:8001/health"

FN_COST = 5000.0  # Unmitigated fraud loss
FP_COST = 150.0   # Customer friction cost


def calculate_financial_loss(y_true, y_pred) -> float:
    fn = sum((yt == 1 and yp == 0) for yt, yp in zip(y_true, y_pred))
    fp = sum((yt == 0 and yp == 1) for yt, yp in zip(y_true, y_pred))
    return (fn * FN_COST) + (fp * FP_COST)


def verify_offline_cost_matrix():
    print("\n========================================================")
    print("GATE 1: Cost-Sensitive Model & Financial Matrix Audit")
    print("========================================================")
    model = joblib.load("ml/models/xgb_classifier.pkl")
    X_test, y_test = joblib.load("ml/artifacts/test_data.pkl")

    y_proba = model.predict_proba(X_test)[:, 1]
    y_pred_cost_opt = (y_proba >= 0.40).astype(int)
    y_pred_naive = [0] * len(y_test)

    opt_loss = calculate_financial_loss(y_test, y_pred_cost_opt)
    naive_loss = calculate_financial_loss(y_test, y_pred_naive)
    savings = naive_loss - opt_loss
    recall = sum((yt == 1 and yp == 1) for yt, yp in zip(y_test, y_pred_cost_opt)) / max(1, sum(y_test))

    print(f"[+] Test Set Samples         : {len(y_test):,}")
    print(f"[+] Fraud Catch Rate (Recall): {recall * 100:.2f}%")
    print(f"[+] Naive Unmitigated Loss   : ${naive_loss:,.2f}")
    print(f"[+] VigilGuard Cost Loss     : ${opt_loss:,.2f}")
    print(f"[+] Net Financial Savings    : ${savings:,.2f}")

    assert savings > 0, "Cost-sensitive model failed to outperform naive baseline!"
    print("[PASS] Gate 1 Verified: Cost matrix financial optimization active.")


def verify_hybrid_scoring_and_shap():
    print("\n========================================================")
    print("GATE 2: Hybrid Rules + XGBoost + SHAP Attribution Audit")
    print("========================================================")
    scorer = FraudScoringEngine()
    explainer = FraudExplainabilityService()

    # Case A: Low-risk baseline transaction
    tx_normal = {
        "amount": 25.00,
        "user_velocity_5m": 0,
        "hour_of_day": 14,
        "night_time": 0,
        "is_foreign": 0,
        "device_type": "Windows",
    }
    res_normal = scorer.evaluate_transaction(tx_normal)

    # Case B: High-value rule trigger -> REVIEW
    tx_high_val = {
        "amount": 12500.00,
        "user_velocity_5m": 1,
        "hour_of_day": 15,
        "night_time": 0,
        "is_foreign": 0,
        "device_type": "MacOS",
    }
    res_high_val = scorer.evaluate_transaction(tx_high_val)
    assert res_high_val["decision"] == "REVIEW"
    assert res_high_val["triggered_rule"] == "HIGH_VALUE_THRESHOLD_EXCEEDED"

    # Case C: High-risk ML fraud profile + SHAP vector generation
    tx_suspicious = {
        "amount": 4200.00,
        "user_velocity_5m": 11,
        "hour_of_day": 3,
        "night_time": 1,
        "is_foreign": 1,
        "device_type": "Android",
    }
    res_suspicious = scorer.evaluate_transaction(tx_suspicious)
    assert res_suspicious["decision"] == "BLOCK", f"Expected BLOCK, got {res_suspicious}"
    assert res_suspicious["risk_score"] > res_normal["risk_score"], "Model failed to differentiate fraud vs normal risk!"

    shap_out = explainer.explain_transaction(tx_suspicious)
    assert "base_probability" in shap_out
    assert len(shap_out["top_attributions"]) == 5
    top_driver = shap_out["top_attributions"][0]

    print(f"[+] Low-Risk Tx Evaluation   : {res_normal['decision']} (Score: {res_normal['risk_score']})")
    print(f"[+] High-Value Rule Decision : {res_high_val['decision']} (Rule: {res_high_val['triggered_rule']})")
    print(f"[+] Suspicious ML Decision   : {res_suspicious['decision']} (Score: {res_suspicious['risk_score']})")
    print(f"[+] Top SHAP Risk Driver     : {top_driver['feature']} (SHAP: {top_driver['shap_value']})")
    print("[PASS] Gate 2 Verified: Rules, XGBoost scoring, and SHAP vectors working.")


async def verify_live_gateway_and_velocity():
    print("\n========================================================")
    print("GATE 3: Live FastAPI Gateway + Redis Velocity + <35ms SLA")
    print("========================================================")
    test_user = f"usr_day21_{uuid.uuid4().hex[:6]}"
    last_tx_id = None
    latencies = []

    async with httpx.AsyncClient(timeout=10.0) as client:
        health = await client.get(HEALTH_URL)
        assert health.status_code == 200, "Gateway /health check failed!"

        for i in range(1, 18):
            tx_id = f"txn_day21_{uuid.uuid4().hex[:8]}"
            last_tx_id = tx_id
            payload = {
                "transaction_id": tx_id,
                "user_id": test_user,
                "amount": 120.00,
                "currency": "USD",
                "merchant_id": "merch_day21",
                "merchant_category": "electronics",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "ip_address": "10.0.0.45",
                "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                "device_fingerprint": "fp_day21_verified",
                "geolocation": {"lat": 28.6139, "lon": 77.2090, "country": "IN"},
            }

            t0 = time.perf_counter()
            resp = await client.post(API_URL, json=payload)
            elapsed_ms = (time.perf_counter() - t0) * 1000
            latencies.append(elapsed_ms)

            assert resp.status_code == 201, f"Request {i} failed: {resp.text}"
            body = resp.json()

            if i == 17:
                assert body["current_velocity_5m"] >= 16
                assert body["evaluation"]["decision"] == "BLOCK"
                assert body["evaluation"]["triggered_rule"] == "EXTREME_VELOCITY_BURST"
                print(f"[+] Request #17 Velocity     : {body['current_velocity_5m']} txns/5m")
                print(f"[+] Request #17 Verdict      : {body['evaluation']['decision']} ({body['evaluation']['triggered_rule']})")

    avg_latency = sum(latencies[1:]) / len(latencies[1:])
    print(f"[+] Warm Average Latency     : {avg_latency:.2f} ms (Target SLA: <35.00 ms)")
    assert avg_latency < 35.0, f"Latency SLA breached: {avg_latency:.2f} ms"
    print("[PASS] Gate 3 Verified: Live Redis sliding window + Sub-35ms Gateway SLA passed.")
    return last_tx_id


def verify_postgres_persistence(expected_tx_id: str):
    print("\n========================================================")
    print("GATE 4: Async Redpanda -> PostgreSQL Pipeline Audit")
    print("========================================================")
    time.sleep(2.5)

    conn = psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname=os.getenv("POSTGRES_DB", "vigilguard"),
        user=os.getenv("POSTGRES_USER", "vigilguard"),
        password=os.getenv("POSTGRES_PASSWORD", "vigilguard123"),
    )
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT transaction_id, user_id, amount, risk_score, decision FROM transactions WHERE transaction_id = %s;",
                (expected_tx_id,),
            )
            row = cur.fetchone()
            assert row is not None, f"Transaction {expected_tx_id} not found in PostgreSQL!"
            print(f"[+] PostgreSQL Record Found  : {row}")
            print("[PASS] Gate 4 Verified: End-to-end streaming & relational persistence confirmed.")
    finally:
        conn.close()


async def main():
    print("Starting VigilGuard Enterprise — Day 21 Phase 3 Integration Verification")
    verify_offline_cost_matrix()
    verify_hybrid_scoring_and_shap()
    last_tx_id = await verify_live_gateway_and_velocity()
    verify_postgres_persistence(last_tx_id)
    print("\nALL 4 PHASE 3 INTEGRATION GATES PASSED! Ready for Phase 4 (Day 22).")


if __name__ == "__main__":
    asyncio.run(main())