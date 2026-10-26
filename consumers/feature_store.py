import redis.asyncio as redis
import os
import time

# Redis Connection Pool Setup
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))

pool = redis.ConnectionPool(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)
redis_client = redis.Redis(connection_pool=pool)

async def increment_user_velocity(user_id: str, timestamp: float = None, window_seconds: int = 300) -> int:
    """
    Day 8 & 11 Feature Store:
    Tracks sliding-window velocity using Redis Sorted Sets (ZSET) asynchronously.
    """
    if timestamp is None:
        timestamp = time.time()
        
    key = f"velocity:user:{user_id}"
    now = float(timestamp)
    window_start = now - window_seconds
    
    # Asynchronous Redis Pipeline
    async with redis_client.pipeline(transaction=True) as pipe:
        pipe.zremrangebyscore(key, 0, window_start)
        pipe.zadd(key, {str(now): now})
        pipe.expire(key, window_seconds)
        pipe.zcard(key)
        results = await pipe.execute()
        
    return int(results[3])

async def get_user_velocity(user_id: str, window_seconds: int = 300) -> int:
    """
    Retrieves current user velocity asynchronously.
    """
    key = f"velocity:user:{user_id}"
    now = time.time()
    window_start = now - window_seconds
    
    async with redis_client.pipeline(transaction=True) as pipe:
        pipe.zremrangebyscore(key, 0, window_start)
        pipe.zcard(key)
        results = await pipe.execute()
        
    return int(results[1])