import redis
import os
import time

# Redis Connection Pool Setup
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))

pool = redis.ConnectionPool(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)
redis_client = redis.Redis(connection_pool=pool)

def increment_user_velocity(user_id: str, timestamp: float = None, window_seconds: int = 300) -> int:
    """
    Day 8 & 11 Feature Store:
    Tracks sliding-window velocity using Redis Sorted Sets (ZSET).
    Removes expired timestamps, logs the new transaction, sets TTL, and returns total count.
    """
    if timestamp is None:
        timestamp = time.time()
        
    key = f"velocity:user:{user_id}"
    now = float(timestamp)
    window_start = now - window_seconds
    
    # Atomic Redis Pipeline
    pipe = redis_client.pipeline()
    # 1. Prune timestamps older than the sliding window boundary
    pipe.zremrangebyscore(key, 0, window_start)
    # 2. Add current transaction timestamp to the sorted set
    pipe.zadd(key, {str(now): now})
    # 3. Set automated key expiration TTL to prevent memory leaks
    pipe.expire(key, window_seconds)
    # 4. Count total active events in the sliding window
    pipe.zcard(key)
    
    results = pipe.execute()
    # results[3] corresponds to the zcard count output
    return int(results[3])

def get_user_velocity(user_id: str, window_seconds: int = 300) -> int:
    """
    Retrieves current user velocity without modifying the store.
    """
    key = f"velocity:user:{user_id}"
    now = time.time()
    window_start = now - window_seconds
    
    pipe = redis_client.pipeline()
    pipe.zremrangebyscore(key, 0, window_start)
    pipe.zcard(key)
    results = pipe.execute()
    
    return int(results[1])