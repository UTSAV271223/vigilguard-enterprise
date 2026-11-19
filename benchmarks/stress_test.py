import asyncio
import time
import uuid
from datetime import datetime, timezone
import httpx

BASE_URL = "http://localhost:8001"
TOKEN_URL = f"{BASE_URL}/v1/auth/token"
TX_URL = f"{BASE_URL}/v1/transactions"


async def acquire_auth_token(client: httpx.AsyncClient) -> str:
    resp = await client.post(
        TOKEN_URL,
        data={"username": "service_client", "password": "gateway_client_pass_2026"},
        timeout=10.0,
    )
    if resp.status_code == 200:
        return resp.json()["access_token"]
    raise RuntimeError(f"Failed to acquire bearer token ({resp.status_code}): {resp.text}")


async def simulate_transaction(
    client: httpx.AsyncClient,
    token: str,
    index: int,
    semaphore: asyncio.Semaphore,
) -> dict:
    headers = {"Authorization": f"Bearer {token}"}

    # Every 10th request simulates an aggressive probe burst from a single shared IP & device
    is_probe = index % 10 == 0
    if is_probe:
        ip_address = "10.99.99.99"
        device_fingerprint = "fp_adversarial_probe_bot"
        amount = 5.0
        merchant_category = "digital_goods"
    else:
        # Spread legitimate traffic across distinct IPs and device fingerprints to test concurrent throughput
        ip_address = f"192.168.{1 + (index // 25)}.{1 + (index % 25)}"
        device_fingerprint = f"fp_device_legit_{index}"
        amount = float(25.0 + (index * 12.5) % 3500.0)
        merchant_category = "electronics"

    payload = {
        "transaction_id": f"txn_stress_{uuid.uuid4().hex[:8]}",
        "user_id": f"usr_stress_{index % 50}",
        "amount": amount,
        "currency": "USD",
        "merchant_id": "merch_stress_test",
        "merchant_category": merchant_category,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "ip_address": ip_address,
        "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) VigilGuardStress/1.0",
        "device_fingerprint": device_fingerprint,
        "geolocation": {"lat": 28.6139, "lon": 77.2090, "country": "IN"},
    }

    async with semaphore:
        start_t = time.perf_counter()
        try:
            resp = await client.post(TX_URL, json=payload, headers=headers, timeout=10.0)
            latency_ms = (time.perf_counter() - start_t) * 1000.0
            return {"status_code": resp.status_code, "latency_ms": latency_ms}
        except Exception as exc:
            latency_ms = (time.perf_counter() - start_t) * 1000.0
            return {"status_code": 599, "error": str(exc), "latency_ms": latency_ms}


async def run_day27_stress_test() -> None:
    print("Starting Day 27: Phase 4 Comprehensive Stack Stress Testing\n")

    semaphore = asyncio.Semaphore(25)

    async with httpx.AsyncClient() as client:
        print("1. Authenticating with Containerized API Gateway...")
        token = await acquire_auth_token(client)
        print(f"   [+] Token acquired successfully: {token[:25]}...\n")

        print("2. Simulating 200 Concurrent Requests (Peak Load & Adversarial Rate Limits)...")
        tasks = [simulate_transaction(client, token, i, semaphore) for i in range(200)]
        results = await asyncio.gather(*tasks)

        status_counts: dict[int, int] = {}
        latencies: list[float] = []
        for r in results:
            code = int(r["status_code"])
            status_counts[code] = status_counts.get(code, 0) + 1
            if r["latency_ms"] > 0:
                latencies.append(float(r["latency_ms"]))

        print("\n3. Stress Test Results Summary:")
        print(f"   Total Requests Sent       : 200")
        print(f"   Response Status Breakdowns: {status_counts}")

        if latencies:
            latencies.sort()
            avg_lat = sum(latencies) / len(latencies)
            p95_lat = latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))]
            p99_lat = latencies[min(len(latencies) - 1, int(len(latencies) * 0.99))]
            print(f"   Average Latency           : {avg_lat:.2f} ms")
            print(f"   P95 Latency               : {p95_lat:.2f} ms")
            print(f"   P99 Latency               : {p99_lat:.2f} ms")

        success_count = status_counts.get(201, 0)
        throttled_count = status_counts.get(429, 0)

        print(f"   Successful Ingress (201)  : {success_count}")
        print(f"   Throttled Probes (429)    : {throttled_count}")

        assert success_count > 0, "No successful transaction ingestions recorded!"
        print("\nDAY 27 PASSED: High-Concurrency & Adversarial Stress Testing Complete!")


if __name__ == "__main__":
    asyncio.run(run_day27_stress_test())