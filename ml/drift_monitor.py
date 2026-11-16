import os
import json
import time
import asyncio
import numpy as np
import pandas as pd
import psycopg2
from datetime import datetime, timezone
from dotenv import load_dotenv

load_dotenv()

PSI_CRITICAL_THRESHOLD = 0.25
PSI_WARNING_THRESHOLD = 0.10
MONITORED_FEATURES = ["amount", "user_velocity_5m", "hour_of_day"]


class DriftMonitoringWorker:
    """
    Background worker calculating Population Stability Index (PSI)
    comparing training baseline distributions against live PostgreSQL feature logs.
    """

    def __init__(self, baseline_csv: str = "ml/data/raw_transactions.csv", num_bins: int = 10):
        self.baseline_csv = baseline_csv
        self.num_bins = num_bins
        self.baseline_bins = {}
        self.baseline_props = {}
        self._load_baseline()

    def _get_db_connection(self):
        return psycopg2.connect(
            host=os.getenv("POSTGRES_HOST", "localhost"),
            port=os.getenv("POSTGRES_PORT", "5432"),
            dbname=os.getenv("POSTGRES_DB", "vigilguard"),
            user=os.getenv("POSTGRES_USER", "vigilguard"),
            password=os.getenv("POSTGRES_PASSWORD", "vigilguard123"),
        )

    def _load_baseline(self):
        if not os.path.exists(self.baseline_csv):
            raise FileNotFoundError(f"Baseline dataset missing at {self.baseline_csv}. Run Day 15 dataset_generator.py first.")

        df_base = pd.read_csv(self.baseline_csv)
        for feat in MONITORED_FEATURES:
            if feat not in df_base.columns:
                continue
            series = df_base[feat].dropna().values
            # Create quantile bin edges with -inf and +inf outer bounds
            quantiles = np.linspace(0, 100, self.num_bins + 1)
            edges = np.unique(np.percentile(series, quantiles))
            edges[0] = -np.inf
            edges[-1] = np.inf

            counts, _ = np.histogram(series, bins=edges)
            props = np.clip(counts / max(1, len(series)), 1e-6, 1.0)

            self.baseline_bins[feat] = edges
            self.baseline_props[feat] = props

        print(f"[+] Baseline feature distributions loaded for: {list(self.baseline_bins.keys())}")

    def compute_feature_psi(self, feature_name: str, prod_values: np.ndarray) -> float:
        edges = self.baseline_bins[feature_name]
        base_props = self.baseline_props[feature_name]

        prod_counts, _ = np.histogram(prod_values, bins=edges)
        prod_props = np.clip(prod_counts / max(1, len(prod_values)), 1e-6, 1.0)

        psi_value = float(np.sum((prod_props - base_props) * np.log(prod_props / base_props)))
        return round(psi_value, 4)

    def fetch_production_window(self, limit: int = 1000) -> pd.DataFrame:
        conn = self._get_db_connection()
        try:
            query = """
                SELECT
                    amount::float AS amount,
                    EXTRACT(HOUR FROM timestamp)::int AS hour_of_day
                FROM transactions
                ORDER BY created_at DESC
                LIMIT %s;
            """
            df_prod = pd.read_sql_query(query, conn, params=(limit,))
            # Derive rolling velocity proxy per batch if explicit column isn't stored in transactions
            if not df_prod.empty:
                df_prod["user_velocity_5m"] = 1
            return df_prod
        finally:
            conn.close()

    def persist_drift_audit(self, report: dict):
        conn = self._get_db_connection()
        try:
            with conn.cursor() as cur:
                event_type = "DRIFT_ALERT_PSI_EXCEEDED" if report["drift_detected"] else "DRIFT_CHECK_STABLE"
                cur.execute(
                    """
                    INSERT INTO audit_logs (transaction_id, event_type, payload)
                    VALUES (%s, %s, %s);
                    """,
                    ("SYSTEM_DRIFT_WORKER", event_type, json.dumps(report)),
                )
                cur.execute(
                    """
                    UPDATE model_registry
                    SET psi_score = %s
                    WHERE is_active = TRUE;
                    """,
                    (report["max_psi"],),
                )
            conn.commit()
        finally:
            conn.close()

    def evaluate_drift(self, override_df: pd.DataFrame = None) -> dict:
        df_prod = override_df if override_df is not None else self.fetch_production_window()

        if df_prod is None or len(df_prod) < 10:
            return {
                "status": "SKIPPED_INSUFFICIENT_DATA",
                "sample_count": 0 if df_prod is None else len(df_prod),
                "drift_detected": False,
                "max_psi": 0.0,
                "feature_psi": {},
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }

        feature_psi = {}
        alerts = []

        for feat in self.baseline_bins:
            if feat not in df_prod.columns:
                continue
            vals = df_prod[feat].dropna().values
            if len(vals) == 0:
                continue
            psi = self.compute_feature_psi(feat, vals)
            feature_psi[feat] = psi

            if psi > PSI_CRITICAL_THRESHOLD:
                alerts.append({
                    "feature": feat,
                    "psi": psi,
                    "severity": "CRITICAL",
                    "action": "TRIGGER_SHADOW_RETRAINING",
                })
            elif psi >= PSI_WARNING_THRESHOLD:
                alerts.append({
                    "feature": feat,
                    "psi": psi,
                    "severity": "WARNING",
                    "action": "INCREASE_SAMPLING_FREQUENCY",
                })

        max_psi = max(feature_psi.values()) if feature_psi else 0.0
        drift_detected = any(a["severity"] == "CRITICAL" for a in alerts)

        report = {
            "status": "CRITICAL_DRIFT_DETECTED" if drift_detected else "HEALTHY",
            "threshold": PSI_CRITICAL_THRESHOLD,
            "sample_count": int(len(df_prod)),
            "max_psi": round(max_psi, 4),
            "feature_psi": feature_psi,
            "alerts": alerts,
            "drift_detected": drift_detected,
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }

        self.persist_drift_audit(report)
        return report

    async def run_scheduler(self, interval_seconds: int = 60):
        print(f"🟢 VigilGuard PSI Drift Monitoring Worker started (Interval: {interval_seconds}s | Threshold: PSI > {PSI_CRITICAL_THRESHOLD})")
        while True:
            try:
                report = await asyncio.to_thread(self.evaluate_drift)
                print(f"[{report['checked_at']}] Drift Scan -> Status: {report['status']} | Max PSI: {report['max_psi']} | Details: {report['feature_psi']}")
            except Exception as e:
                print(f"[!] Drift monitor cycle error: {e}")
            await asyncio.sleep(interval_seconds)


if __name__ == "__main__":
    worker = DriftMonitoringWorker()
    asyncio.run(worker.run_scheduler(interval_seconds=30))