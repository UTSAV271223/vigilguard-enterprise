import os
import joblib
import pandas as pd
import numpy as np

class FraudScoringEngine:
    """
    Hybrid Fraud Scoring Engine combining deterministic pre-filters
    with gradient-boosted machine learning inference.
    """
    def __init__(self, model_path: str = "ml/models/xgb_classifier.pkl", preprocessor_path: str = "ml/artifacts/preprocessor.pkl"):
        print("[*] Initializing Fraud Scoring Engine...")
        if not os.path.exists(model_path) or not os.path.exists(preprocessor_path):
            raise FileNotFoundError("Model or preprocessor artifacts not found. Complete Day 15 and 17 first.")
            
        self.model = joblib.load(model_path)
        self.preprocessor = joblib.load(preprocessor_path)
        print("[+] Scoring engine artifacts loaded successfully.")

    def evaluate_transaction(self, tx_data: dict) -> dict:
        """
        Evaluates a single transaction dictionary through deterministic rules and ML model.
        Returns risk score, decision (APPROVE / REVIEW / BLOCK), and triggers.
        """
        # ==========================================
        # 1. Deterministic Rule-Based Pre-Filters
        # ==========================================
        amount = tx_data.get("amount", 0.0)
        velocity = tx_data.get("user_velocity_5m", 0)
        
        # Hard Rule 1: Negative or zero amount is invalid/malicious
        if amount <= 0:
            return {
                "decision": "BLOCK",
                "risk_score": 1.0,
                "triggered_rule": "INVALID_AMOUNT_ZERO_OR_NEGATIVE",
                "model_probability": 0.0
            }
            
        # Hard Rule 2: Extreme velocity burst (> 15 requests in 5 min) -> Instant Block
        if velocity > 15:
            return {
                "decision": "BLOCK",
                "risk_score": 0.99,
                "triggered_rule": "EXTREME_VELOCITY_BURST",
                "model_probability": 1.0
            }

        # Hard Rule 3: Extreme amount ceiling (> $10,000) -> Mandatory Manual Review
        if amount > 10000.0:
            return {
                "decision": "REVIEW",
                "risk_score": 0.85,
                "triggered_rule": "HIGH_VALUE_THRESHOLD_EXCEEDED",
                "model_probability": 0.80
            }

        # ==========================================
        # 2. Machine Learning Probabilistic Scoring
        # ==========================================
        # Convert incoming telemetry dictionary into DataFrame matching training schema
        df_input = pd.DataFrame([{
            "amount": amount,
            "user_velocity_5m": velocity,
            "hour_of_day": tx_data.get("hour_of_day", 12),
            "night_time": tx_data.get("night_time", 0),
            "is_foreign": tx_data.get("is_foreign", 0),
            "device_type": tx_data.get("device_type", "Windows")
        }])

        # Transform features using fitted preprocessor
        X_transformed = self.preprocessor.transform(df_input)
        
        # Get fraud probability from XGBoost classifier
        fraud_proba = float(self.model.predict_proba(X_transformed)[0][1])
        
        # Determine final decision based on cost-optimized threshold (e.g., 0.65)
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

if __name__ == "__main__":
    # Test scoring engine locally
    engine = FraudScoringEngine()
    
    sample_tx = {
        "amount": 450.00,
        "user_velocity_5m": 2,
        "hour_of_day": 14,
        "night_time": 0,
        "is_foreign": 0,
        "device_type": "iOS"
    }
    
    result = engine.evaluate_transaction(sample_tx)
    print(f"[*] Test Transaction Evaluation Result: {result}")