import os
import numpy as np
import pandas as pd
import psycopg2
from dotenv import load_dotenv
from ml.drift_monitor import DriftMonitoringWorker, PSI_CRITICAL_THRESHOLD

load_dotenv()


def run_day22_verification():
    print("🚀 Starting Day 22: PSI Drift Monitoring Worker Verification\n")
    worker = DriftMonitoringWorker()

    # 1. Test Stable Distribution (Sample directly from training baseline)
    df_base = pd.read_csv("ml/data/raw_transactions.csv")
    df_stable = df_base.sample(n=500, random_state=42)
    stable_report = worker.evaluate_drift(override_df=df_stable)

    print("1. Stable Production Traffic Test:")
    print(f"   Status   : {stable_report['status']}")
    print(f"   Max PSI  : {stable_report['max_psi']}")
    print(f"   Features : {stable_report['feature_psi']}")
    assert stable_report["drift_detected"] is False, "False drift alert on stable data!"
    assert stable_report["max_psi"] < PSI_CRITICAL_THRESHOLD

    # 2. Test Concept Drift Shift (Simulated high-amount + high-velocity attack shift)
    rng = np.random.default_rng(99)
    df_drifted = pd.DataFrame({
        "amount": rng.uniform(4500.0, 9800.0, size=500),
        "user_velocity_5m": rng.integers(9, 15, size=500),
        "hour_of_day": rng.integers(1, 5, size=500),
    })
    drift_report = worker.evaluate_drift(override_df=df_drifted)

    print("\n2. Simulated Behavioral Drift Test (PSI > 0.25):")
    print(f"   Status   : {drift_report['status']}")
    print(f"   Max PSI  : {drift_report['max_psi']}")
    print(f"   Features : {drift_report['feature_psi']}")
    print(f"   Alerts   : {drift_report['alerts']}")
    assert drift_report["drift_detected"] is True, "Failed to detect critical PSI > 0.25 drift!"
    assert drift_report["max_psi"] > PSI_CRITICAL_THRESHOLD

    # 3. Verify PostgreSQL audit_logs recorded the alert
    conn = psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname=os.getenv("POSTGRES_DB", "vigilguard"),
        user=os.getenv("POSTGRES_USER", "vigilguard"),
        password=os.getenv("POSTGRES_PASSWORD", "vigilguard123"),
    )
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT event_type, payload->>'max_psi', created_at
                FROM audit_logs
                WHERE event_type = 'DRIFT_ALERT_PSI_EXCEEDED'
                ORDER BY created_at DESC
                LIMIT 1;
                """
            )
            row = cur.fetchone()
            assert row is not None, "DRIFT_ALERT_PSI_EXCEEDED not found in PostgreSQL audit_logs!"
            print(f"\n3. PostgreSQL Audit Verification:")
            print(f"   Audit Row: Event={row[0]} | Logged Max PSI={row[1]} | Timestamp={row[2]}")
    finally:
        conn.close()

    print("\n🎉 DAY 22 VERIFIED: PSI Drift Monitoring Worker & Audit Logging Complete!")


if __name__ == "__main__":
    run_day22_verification()