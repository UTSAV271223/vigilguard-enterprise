import os
import time
import redis
from dotenv import load_dotenv

load_dotenv()

# Load Redis configuration from environment variables
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))
REDIS_DB = int(os.getenv("REDIS_DB", 0))

# Initialize connection pool for high-throughput concurrency
redis_pool = redis.ConnectionPool(
    host=REDIS_HOST,
    port=REDIS_PORT,
    db=REDIS_DB,
    decode_responses=True
)

def get_redis_client() -> redis.Redis:
    """Returns a Redis client instance from the shared connection pool."""
    return redis.Redis(connection_pool=redis_pool)

def increment_user_velocity(user_id: str, transaction_id: str, window_seconds: int = 300) -> int:
    """
    Tracks sliding-window transaction velocity for a given user using a Redis ZSET.
    
    Parameters:
        - user_id: Unique identifier for the user or card.
        - transaction_id: Unique identifier for the current transaction event.
        - window_seconds: Rolling window duration in seconds (default: 300s / 5 minutes).
        
    Returns:
        - int: Total transaction count within the active rolling window.
    """
    client = get_redis_client()
    now = time.time()
    window_start = now - window_seconds
    
    redis_key = f"velocity:user:{user_id}"
    
    # Use a Redis pipeline for atomicity and race-condition safety
    pipeline = client.pipeline()
    
    # 1. Remove entries older than the sliding window start time
    pipeline.zremrangebyscore(redis_key, 0, window_start)
    
    # 2. Add the current transaction timestamp as the score and ID as the member
    pipeline.zadd(redis_key, {transaction_id: now})
    
    # 3. Get the total count of valid transactions remaining in the window
    pipeline.zcard(redis_key)
    
    # 4. Set an automatic TTL on the key to prevent memory leaks (window + 60s buffer)
    pipeline.expire(redis_key, window_seconds + 60)
    
    # Execute all commands atomically in a single round-trip
    results = pipeline.execute()
    
    # The ZCARD result is the third command executed in the pipeline
    current_velocity = results[2]
    
    return int(current_velocity)