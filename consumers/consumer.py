import asyncio
import json
import os
import sys

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
from sqlalchemy import create_engine, text
from dotenv import load_dotenv
from schemas import TransactionSchema
from feature_store import increment_user_velocity

load_dotenv()

DATABASE_URL = f"postgresql://{os.getenv('POSTGRES_USER')}:{os.getenv('POSTGRES_PASSWORD')}@{os.getenv('POSTGRES_HOST')}:{os.getenv('POSTGRES_PORT')}/{os.getenv('POSTGRES_DB')}"
db_engine = create_engine(DATABASE_URL)

async def consume_telemetry():
    # 1. Consumer listens to raw incoming stream topic
    consumer = AIOKafkaConsumer(
        "transactions.raw",
        bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:29092"),
        group_id="vigilguard-core-consumer-group",
        auto_offset_reset="earliest",
        value_deserializer=lambda x: json.loads(x.decode('utf-8'))
    )
    
    # 2. Producer to route malformed payloads to the quarantine topic
    quarantine_producer = AIOKafkaProducer(
        bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:29092"),
        value_serializer=lambda v: json.dumps(v, default=str).encode('utf-8')
    )
    
    await consumer.start()
    await quarantine_producer.start()
    print("🟢 VigilGuard Consumer Active — Listening to [transactions.raw] & Armed for [transactions.quarantine]...")
    
    try:
        async for msg in consumer:
            payload = msg.value
            tx_id = payload.get("transaction_id", "UNKNOWN_ID")
            
            try:
                # Enforce strict Pydantic validation (Day 3)
                validated_tx = TransactionSchema(**payload)
                
                # Update Redis sliding-window velocity store (Day 6 & 8) [Called synchronously without await]
                velocity_count = increment_user_velocity(validated_tx.user_id)
                
                # Persist valid transaction into PostgreSQL (Day 2 & 7)
                with db_engine.begin() as conn:
                    conn.execute(
                        text("INSERT INTO users (user_id) VALUES (:uid) ON CONFLICT (user_id) DO NOTHING"),
                        {"uid": validated_tx.user_id}
                    )
                    conn.execute(
                        text("""
                            INSERT INTO transactions (transaction_id, user_id, amount, currency, merchant_id, merchant_category, timestamp, ip_address, device_fingerprint, country, decision)
                            VALUES (:tid, :uid, :amt, :curr, :mid, :mcat, :ts, :ip, :df, :country, 'PROCESSED')
                            ON CONFLICT (transaction_id) DO NOTHING
                        """),
                        {
                            "tid": validated_tx.transaction_id,
                            "uid": validated_tx.user_id,
                            "amt": validated_tx.amount,
                            "curr": validated_tx.currency,
                            "mid": validated_tx.merchant_id,
                            "mcat": validated_tx.merchant_category,
                            "ts": validated_tx.timestamp,
                            "ip": validated_tx.ip_address,
                            "df": validated_tx.device_fingerprint,
                            "country": validated_tx.geolocation.country
                        }
                    )
                
                print(f"✅ Processed & Stored -> ID: {tx_id} | User: {validated_tx.user_id} | Velocity (5-min): {velocity_count}")
                
            except Exception as validation_error:
                print(f"🚨 QUARANTINED -> ID: {tx_id} | Reason: {validation_error}")
                
                # Forward malformed payload to Redpanda 'transactions.quarantine' topic (Day 5)
                quarantine_payload = {
                    "transaction_id": tx_id,
                    "raw_payload": payload,
                    "error": str(validation_error)
                }
                await quarantine_producer.send_and_wait("transactions.quarantine", quarantine_payload)
                
                # Also log into PostgreSQL audit logs table
                with db_engine.begin() as conn:
                    conn.execute(
                        text("INSERT INTO audit_logs (transaction_id, event_type, payload) VALUES (:tid, 'QUARANTINE_VALIDATION_ERROR', CAST(:payload_data AS JSONB))"),
                        {"tid": tx_id, "payload_data": json.dumps(quarantine_payload, default=str)}
                    )
                    
    except Exception as e:
        print(f"❌ Consumer Error: {e}")
    finally:
        await consumer.stop()
        await quarantine_producer.stop()

if __name__ == "__main__":
    asyncio.run(consume_telemetry())