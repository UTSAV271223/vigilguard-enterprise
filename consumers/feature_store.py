import redis
import os
from dotenv import load_dotenv

load_dotenv()

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))

# Initialize Redis connection pool
redis_pool = redis.ConnectionPool(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)
redis_client = redis.Redis(connection_pool=redis_pool)

def increment_user_velocity(user_id: str, window_seconds: int = 300) -> int:
    """
    Atomic sliding-window velocity counter.
    Increments the transaction count for a user and sets/refreshes an expiration TTL (default 5 mins).
    """
    key = f"velocity:user:{user_id}"
    try:
        pipeline = redis_client.pipeline()
        pipeline.incr(key)
        pipeline.expire(key, window_seconds)
        results = pipeline.execute()
        current_count = results[0]
        return current_count
    except Exception as e:
        print(f"❌ Redis Feature Store Error for user {user_id}: {e}")
        return 0