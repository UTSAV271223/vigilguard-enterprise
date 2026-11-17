import asyncio
import uuid
import httpx
from datetime import datetime, timezone

BASE_URL = "http://localhost:8001"
TOKEN_URL = f"{BASE_URL}/v1/auth/token"
TX_URL = f"{BASE_URL}/v1/transactions"


async def run_day25_verification():
    print("🚀 Starting Day 25: JWT Authentication & Gateway Token Hardening Verification\n")

    async with httpx.AsyncClient(timeout=10.0) as client:
        # 1. Test Unauthorized Ingress (Expect HTTP 401 without token)
        print("1. Testing Unauthorized Transaction Ingress (Expect HTTP 401):")
        unauth_payload = {
            "transaction_id": f"txn_unauth_{uuid.uuid4().hex[:8]}",
            "user_id": "usr_test",
            "amount": 100.0,
            "currency": "USD",
            "merchant_id": "merch_1",
            "merchant_category": "retail",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "ip_address": "127.0.0.1",
            "user_agent": "Mozilla/5.0",
            "device_fingerprint": "fp_test",
            "geolocation": {"lat": 28.6, "lon": 77.2, "country": "IN"},
        }
        resp = await client.post(TX_URL, json=unauth_payload)
        print(f"   Status Code: {resp.status_code} (Expected 401)")
        assert resp.status_code == 401, "Gateway allowed unauthenticated transaction ingress!"

        # 2. Acquire JWT Token via OAuth2 form endpoint
        print("\n2. Requesting JWT Access Token via /v1/auth/token:")
        token_resp = await client.post(
            TOKEN_URL,
            data={"username": "service_client", "password": "gateway_client_pass_2026"},
        )
        assert token_resp.status_code == 200, f"Token acquisition failed: {token_resp.text}"
        token_data = token_resp.json()
        access_token = token_data["access_token"]
        print(f"   Acquired Token Type: {token_data['token_type']}")
        print(f"   JWT Access Token   : {access_token[:30]}...")

        # 3. Test Authorized Ingress with Bearer Token (Expect HTTP 201)
        print("\n3. Testing Authorized Transaction Ingress with Bearer Token (Expect HTTP 201):")
        auth_headers = {"Authorization": f"Bearer {access_token}"}
        auth_payload = {
            "transaction_id": f"txn_auth_{uuid.uuid4().hex[:8]}",
            "user_id": "usr_secure_01",
            "amount": 250.00,
            "currency": "USD",
            "merchant_id": "merch_secure",
            "merchant_category": "electronics",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "ip_address": "127.0.0.1",
            "user_agent": "Mozilla/5.0 (Windows NT 10.0)",
            "device_fingerprint": "fp_secure_verified",
            "geolocation": {"lat": 28.6139, "lon": 77.2090, "country": "IN"},
        }
        resp_auth = await client.post(TX_URL, json=auth_payload, headers=auth_headers)
        assert resp_auth.status_code == 201, f"Authorized request failed: {resp_auth.text}"
        res_json = resp_auth.json()
        print(f"   Status Code        : {resp_auth.status_code}")
        print(f"   Authenticated User : {res_json['authenticated_client']}")
        print(f"   Evaluation Decision: {res_json['evaluation']['decision']}")

    print("\n🎉 DAY 25 VERIFIED: JWT Authentication & Gateway Security Hardening Complete!")


if __name__ == "__main__":
    asyncio.run(run_day25_verification())