import asyncio
import uuid
import httpx
from datetime import datetime, timezone

API_URL = "http://localhost:8001/v1/transactions"


def build_payload(user_id: str, ip: str, device_fp: str, amount: float) -> dict:
    return {
        "transaction_id": f"txn_adv_{uuid.uuid4().hex[:8]}",
        "user_id": user_id,
        "amount": amount,
        "currency": "USD",
        "merchant_id": "merch_adv_test",
        "merchant_category": "digital_goods",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "ip_address": ip,
        "user_agent": "Mozilla/5.0 (Linux; Android 13) AdversarialProbe/1.0",
        "device_fingerprint": device_fp,
        "geolocation": {"lat": 26.8467, "lon": 80.9462, "country": "IN"},
    }


async def run_day24_verification():
    print("🚀 Starting Day 24: Adversarial Hardening & Probing Defense Verification\n")

    async with httpx.AsyncClient(timeout=10.0) as client:
        # 1. Test Card-Testing Micro-Probe ($0.50 repeated probes)
        micro_user = f"usr_micro_{uuid.uuid4().hex[:6]}"
        micro_ip = f"192.168.55.{uuid.uuid4().int % 200 + 10}"
        micro_fp = f"fp_micro_{uuid.uuid4().hex[:6]}"

        print("1. Testing Card-Testing Micro-Probe Defense ($0.50 burst):")
        for attempt in range(1, 4):
            resp = await client.post(API_URL, json=build_payload(micro_user, micro_ip, micro_fp, 0.50))
            assert resp.status_code == 201, f"Unexpected status: {resp.status_code}"
            data = resp.json()
            if attempt == 3:
                print(f"   Attempt #3 Decision : {data['evaluation']['decision']} | Rule: {data['evaluation']['triggered_rule']}")
                assert data["evaluation"]["decision"] == "BLOCK"
                assert data["evaluation"]["triggered_rule"] == "ADVERSARIAL_MICRO_PROBE"

        # 2. Test Decision-Boundary Probing ($9,999.00 probing)
        bound_user = f"usr_bound_{uuid.uuid4().hex[:6]}"
        bound_ip = f"192.168.66.{uuid.uuid4().int % 200 + 10}"
        bound_fp = f"fp_bound_{uuid.uuid4().hex[:6]}"

        print("\n2. Testing Decision-Boundary Probing Defense ($9,999.00 ceiling test):")
        for attempt in range(1, 3):
            resp = await client.post(API_URL, json=build_payload(bound_user, bound_ip, bound_fp, 9999.00))
            assert resp.status_code == 201
            data = resp.json()
            if attempt == 2:
                print(f"   Attempt #2 Decision : {data['evaluation']['decision']} | Rule: {data['evaluation']['triggered_rule']}")
                assert data["evaluation"]["decision"] == "BLOCK"
                assert data["evaluation"]["triggered_rule"] == "ADVERSARIAL_BOUNDARY_PROBE"

        # 3. Test Device Fingerprint Rate Throttle (25 rapid requests -> HTTP 429)
        flood_ip = f"10.99.{uuid.uuid4().int % 200 + 10}.{uuid.uuid4().int % 200 + 10}"
        flood_fp = f"fp_botnet_{uuid.uuid4().hex[:6]}"
        got_429 = False

        print("\n3. Testing Device Fingerprint Rate Throttle (25 rapid requests, rotating users):")
        for i in range(1, 26):
            rotating_user = f"usr_rot_{uuid.uuid4().hex[:6]}"
            resp = await client.post(API_URL, json=build_payload(rotating_user, flood_ip, flood_fp, 75.00))
            if resp.status_code == 429:
                got_429 = True
                print(f"   Request #{i} Neutralized -> HTTP 429 Too Many Requests: {resp.json()['detail']}")
                break

        assert got_429 is True, "Device fingerprint rate limiter failed to return HTTP 429!"

    print("\n🎉 DAY 24 VERIFIED: Adversarial Rate-Limiting & Probing Fallback Defense Active!")


if __name__ == "__main__":
    asyncio.run(run_day24_verification())