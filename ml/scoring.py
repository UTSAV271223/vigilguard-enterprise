import os
import joblib
import pandas as pd
import numpy as np


class FraudScoringEngine:
    def __init__(self, model_path: str = "ml/models/xgb_classifier.pkl", preprocessor_path: str = "ml/artifacts/preprocessor.pkl"):
        print("[*] Initializing Fraud Scoring Engine...")
        if not os.path.exists(model_path) or not os.path.exists(preprocessor_path):
            raise FileNotFoundError("Model or preprocessor artifacts not found.")

        self.model = joblib.load(model_path)
        self.preprocessor = joblib.load(preprocessor_path)
        print("[+] Scoring engine artifacts loaded successfully.")

    def evaluate_transaction(self, tx_data: dict) -> dict:
        amount = float(tx_data.get("amount", 0.0))
        velocity = int(tx_data.get("user_velocity_5m", 0))
        ip_vel_1m = int(tx_data.get("ip_velocity_1m", 1))
        device_vel_1m = int(tx_data.get("device_velocity_1m", 1))

        if amount <= 0:
            return {"decision": "BLOCK", "risk_score": 1.0, "triggered_rule": "INVALID_AMOUNT_ZERO_OR_NEGATIVE", "model_probability": 0.0}

        if velocity > 15:
            return {"decision": "BLOCK", "risk_score": 0.99, "triggered_rule": "EXTREME_VELOCITY_BURST", "model_probability": 1.0}

        # Adversarial Rule A: Card-testing micro-probe ($0.01 - $1.00 bursts)
        if 0 < amount <= 1.00 and (velocity >= 3 or device_vel_1m >= 3 or ip_vel_1m >= 5):
            return {"decision": "BLOCK", "risk_score": 0.98, "triggered_rule": "ADVERSARIAL_MICRO_PROBE", "model_probability": 0.98}

        # Adversarial Rule B: Decision-boundary probing ($9,500 - $10,000)
        if 9500.0 <= amount <= 10000.0 and (velocity >= 2 or device_vel_1m >= 2):
            return {"decision": "BLOCK", "risk_score": 0.96, "triggered_rule": "ADVERSARIAL_BOUNDARY_PROBE", "model_probability": 0.96}

        if amount > 10000.0:
            return {"decision": "REVIEW", "risk_score": 0.85, "triggered_rule": "HIGH_VALUE_THRESHOLD_EXCEEDED", "model_probability": 0.80}

        df_input = pd.DataFrame([{
            "amount": amount,
            "user_velocity_5m": velocity,
            "hour_of_day": tx_data.get("hour_of_day", 12),
            "night_time": tx_data.get("night_time", 0),
            "is_foreign": tx_data.get("is_foreign", 0),
            "device_type": tx_data.get("device_type", "Windows")
        }])

        X_transformed = self.preprocessor.transform(df_input)
        fraud_proba = float(self.model.predict_proba(X_transformed)[0][1])

        if fraud_proba >= 0.75:
            decision = "BLOCK"
        elif fraud_proba >= 0.40:
            decision = "REVIEW"
        else:
            decision = "APPROVE"

        return {
            "decision": decision,
            "risk_score": round(fraud_proba, 4),
            "triggered_rule": None,
            "model_probability": round(fraud_proba, 4)
        }