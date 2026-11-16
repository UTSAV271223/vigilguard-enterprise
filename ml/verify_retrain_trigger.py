import os
import numpy as np
import pandas as pd
import psycopg2
from dotenv import load_dotenv
from ml.retrain_trigger import AutomatedRetrainingPipeline

load_dotenv()


def run_day23_verification():
    print("🚀 Starting Day 23: KS-Test & Automated Shadow-Model Retraining Verification\n")
    pipeline = AutomatedRetrainingPipeline()

    # 1. Verify Stable Traffic Does NOT Trigger Shadow Retraining
    df_base = pd.read_csv("ml/data/raw_transactions.csv")
    df_stable = df_base.sample(n=500, random_state=101)
    stable_res = pipeline.evaluate_and_trigger(df_prod=df_stable)

    print("1. Stable Baseline Check (Expect No Retraining):")
    print(f"   PSI Max               : {stable_res['psi_max']}")
    print(f"   KS Triggered          : {stable_res['ks_triggered']}")
    print(f"   Retraining Triggered  : {stable_res['retraining_triggered']}")
    assert stable_res["retraining_triggered"] is False, "False retraining triggered on stable baseline!"

    # 2. Simulate Behavioral Shift + New Attack Pattern -> Trigger PSI + KS + Shadow Model
    rng = np.random.default_rng(2026)
    n_samples = 1500
    target_col = "is_fraud" if "is_fraud" in df_base.columns else "label"

    amounts = rng.uniform(3200.0, 9500.0, size=n_samples)
    velocities = rng.integers(7, 15, size=n_samples)
    hours = rng.integers(0, 5, size=n_samples)
    is_foreign = rng.choice([0, 1], size=n_samples, p=[0.2, 0.8])
    devices = rng.choice(["Android", "Windows", "iOS", "MacOS", "Linux"], size=n_samples)
    labels = ((amounts > 4500.0) & (velocities >= 9)).astype(int)

    df_shifted = pd.DataFrame({
        "amount": amounts,
        "user_velocity_5m": velocities,
        "hour_of_day": hours,
        "night_time": np.ones(n_samples, dtype=int),
        "is_foreign": is_foreign,
        "device_type": devices,
        target_col: labels,
    })

    drift_res = pipeline.evaluate_and_trigger(df_prod=df_shifted, df_labeled_batch=df_shifted)

    print("\n2. Behavioral Shift Check (Expect PSI + KS Alert & Shadow Retraining):")
    print(f"   PSI Max               : {drift_res['psi_max']}")
    print(f"   KS Triggered          : {drift_res['ks_triggered']}")
    for feat, stats in drift_res["ks_details"].items():
        print(f"     - {feat}: KS_stat={stats['ks_statistic']}, p_value={stats['p_value']}, shifted={stats['significant_shift']}")
    print(f"   Retraining Triggered  : {drift_res['retraining_triggered']}")
    print(f"   Shadow Model Report   : {drift_res['shadow_model_report']}")

    assert drift_res["retraining_triggered"] is True, "Retraining failed to trigger under PSI + KS drift!"
    assert os.path.exists("ml/models/shadow_xgb_classifier.pkl"), "Shadow model artifact was not saved!"

    # 3. Verify PostgreSQL model_registry & audit_logs Entries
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
                SELECT model_id, version, auc_roc, psi_score, is_active
                FROM model_registry
                WHERE model_id = %s;
                """,
                (drift_res["shadow_model_report"]["shadow_model_id"],),
            )
            reg_row = cur.fetchone()
            assert reg_row is not None, "Shadow model not registered in PostgreSQL model_registry!"
            print(f"\n3. PostgreSQL Model Registry Verification:")
            print(f"   Registered Shadow Row : {reg_row}")
    finally:
        conn.close()

    print("\n🎉 DAY 23 VERIFIED: Automated KS-Tests & Shadow-Model Retraining Pipeline Complete!")


if __name__ == "__main__":
    run_day23_verification()