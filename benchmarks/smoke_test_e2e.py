import os
import subprocess
import time
from datetime import datetime, timezone
import httpx
from dotenv import load_dotenv

load_dotenv()

BASE_URL = os.getenv("GATEWAY_URL", "http://localhost:8001")
UI_URL = os.getenv("UI_URL", "http://localhost:5173")
USERNAME = os.getenv("ANALYST_USERNAME", "service_client")
PASSWORD = os.getenv("ANALYST_PASSWORD", "gateway_client_pass_2026")


def check_docker_services():
    res = subprocess.run(
        ["docker", "compose", "ps", "--format", "{{.Name}}\t{{.State}}"],
        capture_output=True,
        text=True,
        check=True,
    )
    lines = [line.strip() for line in res.stdout.strip().splitlines() if line.strip()]
    assert len(lines) >= 5, f"Expected at least 5 containers, got: {lines}"
    for line in lines:
        name, state = line.split("\t", 1)
        assert state.lower() == "running", f"Container {name} is not running (state={state})"
    print("[PASS] Docker containers running (" + str(len(lines)) + "): " + ", ".join(lines))


def run_smoke_test():
    check_docker_services()

    with httpx.Client(timeout=10.0) as client:
        health = client.get(f"{BASE_URL}/health")
        assert health.status_code == 200, f"Health check failed: {health.status_code}"
        print("[PASS] Gateway /health -> HTTP 200")

        token_resp = client.post(
            f"{BASE_URL}/v1/auth/token",
            data={"username": USERNAME, "password": PASSWORD},
        )
        assert token_resp.status_code == 200, f"Auth failed: {token_resp.status_code} {token_resp.text}"
        token = token_resp.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        print("[PASS] OAuth2 JWT token acquired")

        txn_id = f"txn_smoke_{int(time.time())}"
        payload = {
            "transaction_id": txn_id,
            "user_id": "usr_smoke_001",
            "amount": 145.50,
            "currency": "USD",
            "merchant_id": "merch_9001",
            "merchant_category": "retail",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "ip_address": "198.51.100.24",
            "user_agent": "VigilGuard-SmokeTest/1.0",
            "device_fingerprint": "fp_smoke_device_001",
            "geolocation": {"lat": 40.7128, "lon": -74.0060, "country": "US"},
        }
        ingest_resp = client.post(f"{BASE_URL}/v1/transactions", json=payload, headers=headers)
        assert ingest_resp.status_code in (200, 201), f"Ingest failed: {ingest_resp.status_code} {ingest_resp.text}"
        print(f"[PASS] Valid transaction ingested ({txn_id}) -> HTTP {ingest_resp.status_code}")

        bad_payload = dict(payload, transaction_id=f"{txn_id}_bad", amount=-25.0)
        bad_resp = client.post(f"{BASE_URL}/v1/transactions", json=bad_payload, headers=headers)
        assert bad_resp.status_code in (400, 422), f"Expected 400/422 for bad payload, got {bad_resp.status_code}"
        print(f"[PASS] Invalid payload rejected cleanly -> HTTP {bad_resp.status_code}")

        time.sleep(2.5)
        overview_resp = client.get(f"{BASE_URL}/v1/analyst/overview", headers=headers)
        assert overview_resp.status_code == 200, f"Overview failed: {overview_resp.status_code}"

        txns_resp = client.get(f"{BASE_URL}/v1/analyst/transactions?limit=20", headers=headers)
        assert txns_resp.status_code == 200, f"Transactions fetch failed: {txns_resp.status_code}"
        txns_data = txns_resp.json()
        txn_list = txns_data if isinstance(txns_data, list) else txns_data.get("transactions", [])
        found = any(item.get("transaction_id") == txn_id for item in txn_list)
        assert found, f"Transaction {txn_id} not found in /v1/analyst/transactions yet"
        print("[PASS] End-to-end stream -> consumer -> PostgreSQL verified")

        try:
            ui_resp = client.get(UI_URL, timeout=3.0)
            assert ui_resp.status_code == 200, f"UI returned {ui_resp.status_code}"
            print(f"[PASS] Analyst UI reachable at {UI_URL}")
        except httpx.RequestError:
            print(f"[INFO] Analyst UI not running at {UI_URL} (optional: run 'cd ui && npm run dev')")


if __name__ == "__main__":
    run_smoke_test()
    print("\nDAY 30 SMOKE TEST PASSED: VigilGuard Enterprise is complete and ready.")