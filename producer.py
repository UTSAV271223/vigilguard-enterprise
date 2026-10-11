import asyncio
import json
import random
from datetime import datetime
from aiokafka import AIOKafkaProducer

async def produce_telemetry():
    # Connected via the external port (29092) mapped on your host machine
    producer = AIOKafkaProducer(
        bootstrap_servers='localhost:29092',
        value_serializer=lambda v: json.dumps(v, default=str).encode('utf-8')
    )
    await producer.start()
    print("🚀 VigilGuard Telemetry Producer Active — Streaming to Redpanda...")
    
    try:
        while True:
            payload = {
                "transaction_id": f"txn_{random.randint(100000, 999999)}",
                "user_id": f"usr_{random.randint(1000, 9999)}",
                "amount": round(random.uniform(10.0, 3500.0), 2),
                "currency": "USD",
                "merchant_id": f"merch_{random.choice(['elec', 'apparel', 'travel', 'food'])}",
                "merchant_category": random.choice(["retail", "online", "subscriptions"]),
                "timestamp": datetime.utcnow().isoformat(),
                "ip_address": f"192.168.{random.randint(0,255)}.{random.randint(0,255)}",
                "user_agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
                "device_fingerprint": f"df_{random.randint(10000, 99999)}",
                "geolocation": {
                    "lat": round(random.uniform(-90, 90), 4),
                    "lon": round(random.uniform(-180, 180), 4),
                    "country": random.choice(["US", "GB", "IN", "CA", "DE"])
                }
            }
            
            await producer.send_and_wait("transactions-topic", payload)
            print(f"📦 Dispatched -> ID: {payload['transaction_id']} | User: {payload['user_id']} | Amount: ${payload['amount']}")
            await asyncio.sleep(1.0)
            
    except Exception as e:
        print(f"❌ Error in telemetry stream: {e}")
    finally:
        await producer.stop()

if __name__ == "__main__":
    asyncio.run(produce_telemetry())