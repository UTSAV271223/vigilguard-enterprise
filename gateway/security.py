import os
import time
import uuid
import redis.asyncio as redis
from dotenv import load_dotenv

load_dotenv()

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
redis_security_client = redis.from_url(REDIS_URL, decode_responses=True)

IP_RATE_LIMIT_MAX = int(os.getenv("IP_RATE_LIMIT_MAX", "30"))
DEVICE_RATE_LIMIT_MAX = int(os.getenv("DEVICE_RATE_LIMIT_MAX", "20"))
RATE_WINDOW_SECONDS = int(os.getenv("RATE_WINDOW_SECONDS", "60"))


async def check_and_increment_adversarial_throttles(
    ip_address: str,
    device_fingerprint: str,
    window_seconds: int = RATE_WINDOW_SECONDS,
) -> dict:
    now = time.time()
    cutoff = now - window_seconds
    ip_key = f"throttle:ip:{ip_address}"
    device_key = f"throttle:device:{device_fingerprint}"

    member_id = f"{now}:{uuid.uuid4().hex[:8]}"

    async with redis_security_client.pipeline(transaction=True) as pipe:
        pipe.zremrangebyscore(ip_key, 0, cutoff)
        pipe.zadd(ip_key, {member_id: now})
        pipe.zcard(ip_key)
        pipe.expire(ip_key, window_seconds + 10)

        pipe.zremrangebyscore(device_key, 0, cutoff)
        pipe.zadd(device_key, {member_id: now})
        pipe.zcard(device_key)
        pipe.expire(device_key, window_seconds + 10)

        results = await pipe.execute()

    ip_count = int(results[2])
    device_count = int(results[6])

    blocked = False
    reason = None

    if ip_count > IP_RATE_LIMIT_MAX:
        blocked = True
        reason = f"IP_RATE_LIMIT_EXCEEDED ({ip_count}/{IP_RATE_LIMIT_MAX} per {window_seconds}s)"
    elif device_count > DEVICE_RATE_LIMIT_MAX:
        blocked = True
        reason = f"DEVICE_RATE_LIMIT_EXCEEDED ({device_count}/{DEVICE_RATE_LIMIT_MAX} per {window_seconds}s)"

    return {
        "blocked": blocked,
        "reason": reason,
        "ip_velocity_1m": ip_count,
        "device_velocity_1m": device_count,
        "ip_limit": IP_RATE_LIMIT_MAX,
        "device_limit": DEVICE_RATE_LIMIT_MAX,
    }