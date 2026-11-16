import os
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"

import json
import uuid
import joblib
import numpy as np
import pandas as pd
import psycopg2
from datetime import datetime, timezone
from scipy.stats import ks_2samp
from sklearn.metrics import roc_auc_score
from xgboost import XGBClassifier
from dotenv import load_dotenv

from ml.drift_monitor import DriftMonitoringWorker, PSI_CRITICAL_THRESHOLD, MONITORED_FEATURES

load_dotenv()

KS_P_VALUE_THRESHOLD = 0.01
FN_COST = 5000.0
FP_COST = 150.0
FRAUD_WEIGHT = FN_COST / FP_COST  # ~33.33x sample weight


class AutomatedRetrainingPipeline:
    """
    Combines PSI drift alerts with Kolmogorov-Smirnov (KS) statistical tests
    to trigger cost-sensitive shadow-model retraining and champion-challenger evaluation.
    """

    def __init__(
        self,
        baseline_csv: str = "ml/data/raw_transactions.csv",
        champion_model_path: str = "ml/models/xgb_classifier.pkl",
        preprocessor_path: str = "ml/artifacts/preprocessor.pkl",
        shadow_model_path: str = "ml/models/shadow_xgb_classifier.pkl",
    ):
        self.baseline_csv = baseline_csv
        self.champion_model_path = champion_model_path
        self.preprocessor_path = preprocessor_path
        self.shadow_model_path = shadow_model_path

        self.drift_worker = DriftMonitoringWorker(baseline_csv=baseline_csv)
        self.df_baseline = pd.read_csv(baseline_csv)
        self.preprocessor = joblib.load(preprocessor_path)

    def _get_db_connection(self):
        return psycopg2.connect(
            host=os.getenv("POSTGRES_HOST", "localhost"),
            port=os.getenv("POSTGRES_PORT", "5432"),
            dbname=os.getenv("POSTGRES_DB", "vigilguard"),
            user=os.getenv("POSTGRES_USER", "vigilguard"),
            password=os.getenv("POSTGRES_PASSWORD", "vigilguard123"),
        )

    def run_ks_tests(self, df_prod: pd.DataFrame) -> dict:
        """
        Executes two-sample Kolmogorov-Smirnov (KS) tests comparing baseline vs. production features.
        """
        ks_results = {}
        significant_shifts = []

        for feat in MONITORED_FEATURES:
            if feat not in self.df_baseline.columns or feat not in df_prod.columns:
                continue
            base_vals = self.df_baseline[feat].dropna().values
            prod_vals = df_prod[feat].dropna().values
            if len(prod_vals) < 10:
                continue

            stat, p_val = ks_2samp(base_vals, prod_vals)
            is_shifted = bool(p_val < KS_P_VALUE_THRESHOLD)

            ks_results[feat] = {
                "ks_statistic": round(float(stat), 4),
                "p_value": round(float(p_val), 6),
                "significant_shift": is_shifted,
            }
            if is_shifted:
                significant_shifts.append(feat)

        return {
            "ks_triggered": len(significant_shifts) > 0,
            "shifted_features": significant_shifts,
            "details": ks_results,
        }

    def _calculate_cost_loss(self, y_true: np.ndarray, y_proba: np.ndarray, threshold: float = 0.40) -> float:
        y_pred = (y_proba >= threshold).astype(int)
        fn = np.sum((y_true == 1) & (y_pred == 0))
        fp = np.sum((y_true == 0) & (y_pred == 1))
        return float((fn * FN_COST) + (fp * FP_COST))

    def train_and_evaluate_shadow_model(self, df_new_labeled: pd.DataFrame) -> dict:
        """
        Trains a candidate shadow XGBoost classifier on combined baseline + recent shifted telemetry,
        evaluates financial loss against the active champion model, and logs results to PostgreSQL.
        """
        feature_cols = ["amount", "user_velocity_5m", "hour_of_day", "night_time", "is_foreign", "device_type"]
        target_col = "is_fraud" if "is_fraud" in self.df_baseline.columns else "label"

        # Sample historical anchor data + combine with shifted production batch
        df_anchor = self.df_baseline.sample(n=min(10000, len(self.df_baseline)), random_state=42)
        df_combined = pd.concat([df_anchor[feature_cols + [target_col]], df_new_labeled[feature_cols + [target_col]]], ignore_index=True)

        X_all = self.preprocessor.transform(df_combined[feature_cols])
        y_all = df_combined[target_col].values

        # Train/Validation split (80/20)
        split_idx = int(len(y_all) * 0.8)
        X_train, X_val = X_all[:split_idx], X_all[split_idx:]
        y_train, y_val = y_all[:split_idx], y_all[split_idx:]

        # Apply Day 16 cost-sensitive sample weights
        sample_weights = np.where(y_train == 1, FRAUD_WEIGHT, 1.0)

        shadow_model = XGBClassifier(
            n_estimators=120,
            max_depth=5,
            learning_rate=0.08,
            subsample=0.85,
            colsample_bytree=0.85,
            random_state=42,
            n_jobs=1,
            eval_metric="logloss",
        )
        shadow_model.fit(X_train, y_train, sample_weight=sample_weights)

        # Save shadow artifact
        os.makedirs(os.path.dirname(self.shadow_model_path), exist_ok=True)
        joblib.dump(shadow_model, self.shadow_model_path)

        # Champion vs. Challenger evaluation on shifted validation slice
        champion_model = joblib.load(self.champion_model_path)
        champ_proba = champion_model.predict_proba(X_val)[:, 1]
        shadow_proba = shadow_model.predict_proba(X_val)[:, 1]

        champ_loss = self._calculate_cost_loss(y_val, champ_proba)
        shadow_loss = self._calculate_cost_loss(y_val, shadow_proba)
        shadow_auc = float(roc_auc_score(y_val, shadow_proba)) if len(np.unique(y_val)) > 1 else 0.0

        promote_shadow = bool(shadow_loss <= champ_loss)
        model_id = f"xgb_shadow_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:4]}"
        version = f"v2.3-shadow-{uuid.uuid4().hex[:4]}"

        return {
            "shadow_model_id": model_id,
            "version": version,
            "artifact_path": self.shadow_model_path,
            "shadow_auc_roc": round(shadow_auc, 4),
            "champion_financial_loss": round(champ_loss, 2),
            "shadow_financial_loss": round(shadow_loss, 2),
            "net_loss_reduction": round(champ_loss - shadow_loss, 2),
            "eligible_for_promotion": promote_shadow,
        }

    def _record_retraining_event(self, psi_report: dict, ks_report: dict, shadow_eval: dict | None):
        conn = self._get_db_connection()
        try:
            with conn.cursor() as cur:
                if shadow_eval is not None:
                    cur.execute(
                        """
                        INSERT INTO model_registry (model_id, version, auc_roc, psi_score, is_active)
                        VALUES (%s, %s, %s, %s, %s);
                        """,
                        (
                            shadow_eval["shadow_model_id"],
                            shadow_eval["version"],
                            shadow_eval["shadow_auc_roc"],
                            psi_report["max_psi"],
                            False,  # Keep as shadow candidate until human/automated canary approval
                        ),
                    )

                audit_payload = {
                    "psi_max": psi_report["max_psi"],
                    "ks_triggered": ks_report["ks_triggered"],
                    "ks_shifted_features": ks_report["shifted_features"],
                    "shadow_evaluation": shadow_eval,
                    "evaluated_at": datetime.now(timezone.utc).isoformat(),
                }
                event_type = "SHADOW_RETRAINING_COMPLETED" if shadow_eval else "DRIFT_CHECK_NO_RETRAIN"
                cur.execute(
                    """
                    INSERT INTO audit_logs (transaction_id, event_type, payload)
                    VALUES (%s, %s, %s);
                    """,
                    ("SYSTEM_RETRAIN_ORCHESTRATOR", event_type, json.dumps(audit_payload)),
                )
            conn.commit()
        finally:
            conn.close()

    def evaluate_and_trigger(self, df_prod: pd.DataFrame, df_labeled_batch: pd.DataFrame = None) -> dict:
        psi_report = self.drift_worker.evaluate_drift(override_df=df_prod)
        ks_report = self.run_ks_tests(df_prod)

        should_retrain = bool(psi_report["drift_detected"] and ks_report["ks_triggered"])
        shadow_eval = None

        if should_retrain:
            if df_labeled_batch is None:
                df_labeled_batch = df_prod.copy()
                if "is_fraud" not in df_labeled_batch.columns and "label" not in df_labeled_batch.columns:
                    # Infer conservative labels from extreme risk heuristics if ground truth isn't attached yet
                    target_col = "is_fraud" if "is_fraud" in self.df_baseline.columns else "label"
                    df_labeled_batch[target_col] = ((df_labeled_batch["amount"] > 3500) | (df_labeled_batch["user_velocity_5m"] > 8)).astype(int)
            shadow_eval = self.train_and_evaluate_shadow_model(df_labeled_batch)

        self._record_retraining_event(psi_report, ks_report, shadow_eval)

        return {
            "retraining_triggered": should_retrain,
            "psi_max": psi_report["max_psi"],
            "psi_critical": psi_report["drift_detected"],
            "ks_triggered": ks_report["ks_triggered"],
            "ks_details": ks_report["details"],
            "shadow_model_report": shadow_eval,
        }