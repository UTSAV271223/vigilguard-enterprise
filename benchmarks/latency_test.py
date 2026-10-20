import asyncio
import time
import uuid
import httpx
from datetime import datetime, timezone

# Configuration
GATEWAY_URL = "http://localhost:8001/v1/transactions"
TOTAL_REQUESTS = 100  # Total concurrent test requests
CONCURRENCY_LIMIT = 20 # Max simultaneous connections

async def send_test_request(client: httpx.AsyncClient, semaphore: asyncio.Semaphore):
    """Sends a single valid transaction payload and measures round-trip latency."""
    payload = {
        "transaction_id": f"txn_bench_{uuid.uuid4().hex[:8]}",
        "user_id": f"usr_{uuid.uuid4().hex[:6]}",
        "amount": round(float(100.0 + (hash(uuid.uuid4().hex) % 5000)), 2),
        "currency": "USD",
        "merchant_id": "mer_bench_99",
        "merchant_category": "retail",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "ip_address": "192.168.1.50",
        "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) BenchmarkAgent",
        "device_fingerprint": "df_bench_secure_hash_12345",
        "geolocation": {
            "country": "US",
            "city": "New York",
            "lat": 40.7128,
            "lon": -74.0060
        }
    }

    async with semaphore:
        start_time = time.perf_counter()
        try:
            response = await client.post(GATEWAY_URL, json=payload, timeout=5.0)
            end_time = time.perf_counter()
            latency_ms = (end_time - start_time) * 1000.0
            return response.status_code == 201, latency_ms
        except Exception as e:
            end_time = time.perf_counter()
            latency_ms = (end_time - start_time) * 1000.0
            print(f"❌ Request failed: {e}")
            return False, latency_ms

async def run_benchmark():
    print(f"⚡ Starting VigilGuard Latency Benchmark...")
    print(f"Target URL: {GATEWAY_URL}")
    print(f"Total Requests: {TOTAL_REQUESTS} | Concurrency Limit: {CONCURRENCY_LIMIT}\n")

    semaphore = asyncio.Semaphore(CONCURRENCY_LIMIT)
    
    limits = httpx.Limits(max_keepalive_connections=20, max_connections=50)
    async with httpx.AsyncClient(limits=limits) as client:
        # Warm-up request
        try:
            await client.get("http://localhost:8001/health")
        except:
            print("⚠️ Warning: Gateway health check failed. Ensure FastAPI is running on port 8001!")
            return

        start_total = time.perf_counter()
        tasks = [send_test_request(client, semaphore) for _ in range(TOTAL_REQUESTS)]
        results = await asyncio.gather(*tasks)
        end_total = time.perf_counter()

    # Process Metrics
    successes = [lat for success, lat in results if success]
    failures = [lat for success, lat in results if not success]
    
    if not successes:
        print("❌ All benchmark requests failed. Check if your FastAPI gateway and Redpanda/Redis containers are running.")
        return

    successes.sort()
    total_time = (end_total - start_total) * 1000.0
    
    avg_latency = sum(successes) / len(successes)
    p95_latency = successes[int(len(successes) * 0.95)]
    p99_latency = successes[int(len(successes) * 0.99)]
    max_latency = successes[-1]
    min_latency = successes[0]

    print("=" * 50)
    print("📊 VIGILGUARD LATENCY BENCHMARK RESULTS")
    print("=" * 50)
    print(f"Total Successful Requests : {len(successes)}/{TOTAL_REQUESTS}")
    print(f"Failed / Dropped Requests : {len(failures)}")
    print(f"Total Test Duration       : {total_time:.2f} ms")
    print(f"Average Latency (Avg)     : {avg_latency:.2f} ms")
    print(f"Minimum Latency (Min)     : {min_latency:.2f} ms")
    print(f"95th Percentile (P95)     : {p95_latency:.2f} ms")
    print(f"99th Percentile (P99)     : {p99_latency:.2f} ms")
    print(f"Maximum Latency (Max)     : {max_latency:.2f} ms")
    print("-" * 50)

    # SLA Verification Check
    if p95_latency < 50.0:
        print("✅ SLA PASSED: P95 latency is under the 50ms performance threshold!")
    else:
        print("⚠️ SLA WARNING: P95 latency exceeded 50ms. Optimize Redis connection pool or async workers.")
    print("=" * 50)

if __name__ == "__main__":
    asyncio.run(run_benchmark())