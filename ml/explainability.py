import os
import joblib
import numpy as np
import pandas as pd
import shap

class FraudExplainabilityService:
    """
    Real-time SHAP Explainability Service for VigilGuard Enterprise.
    Calculates feature attribution weights and formats them into structured JSON.
    """
    def __init__(self, model_path: str = "ml/models/xgb_classifier.pkl", preprocessor_path: str = "ml/artifacts/preprocessor.pkl"):
        print("[*] Initializing SHAP Explainability Service...")
        if not os.path.exists(model_path) or not os.path.exists(preprocessor_path):
            raise FileNotFoundError("Model or preprocessor artifacts not found. Complete Day 15 and 17 first.")
            
        self.model = joblib.load(model_path)
        self.preprocessor = joblib.load(preprocessor_path)
        
        # Initialize TreeExplainer with the trained XGBoost model
        self.explainer = shap.TreeExplainer(self.model)
        
        # Define transformed feature names for readable mapping
        self.num_features = ["amount", "user_velocity_5m", "hour_of_day", "night_time", "is_foreign"]
        try:
            cat_encoder = self.preprocessor.named_transformers_["cat"]
            cat_features = list(cat_encoder.get_feature_names_out(["device_type"]))
        except Exception:
            cat_features = ["device_type_iOS", "device_type_Android", "device_type_Windows", "device_type_MacOS", "device_type_Linux"]
            
        self.feature_names = self.num_features + cat_features
        print("[+] SHAP Explainer initialized successfully.")

    def explain_transaction(self, tx_data: dict) -> dict:
        """
        Calculates SHAP feature attributions for a single transaction payload
        and returns a structured, human-readable explanation dictionary.
        """
        # 1. Convert incoming telemetry dict to DataFrame matching training schema
        df_input = pd.DataFrame([{
            "amount": tx_data.get("amount", 0.0),
            "user_velocity_5m": tx_data.get("user_velocity_5m", 0),
            "hour_of_day": tx_data.get("hour_of_day", 12),
            "night_time": tx_data.get("night_time", 0),
            "is_foreign": tx_data.get("is_foreign", 0),
            "device_type": tx_data.get("device_type", "Windows")
        }])

        # 2. Transform input using fitted preprocessor
        X_transformed = self.preprocessor.transform(df_input)

        # 3. Calculate SHAP values
        shap_values = self.explainer(X_transformed)
        
        # Extract values for fraud class (class 1)
        vals = shap_values.values
        if len(vals.shape) == 3:
            instance_shap = vals[0, :, 1]
            base_value = float(self.explainer.expected_value[1]) if isinstance(self.explainer.expected_value, (list, np.ndarray)) else float(self.explainer.expected_value)
        else:
            instance_shap = vals[0]
            base_value = float(self.explainer.expected_value)

        # 4. Map feature names to SHAP attribution values and sort by magnitude
        attributions = []
        for name, val in zip(self.feature_names, instance_shap):
            attributions.append({
                "feature": name,
                "shap_value": round(float(val), 4),
                "absolute_impact": round(float(abs(val)), 4)
            })

        # Sort by absolute impact descending (top risk drivers first)
        attributions = sorted(attributions, key=lambda x: x["absolute_impact"], reverse=True)

        return {
            "base_probability": round(base_value, 4),
            "top_attributions": attributions[:5]  # Top 5 contributing drivers
        }

if __name__ == "__main__":
    service = FraudExplainabilityService()
    sample_tx = {
        "amount": 3500.0,
        "user_velocity_5m": 9,
        "hour_of_day": 3,
        "night_time": 1,
        "is_foreign": 1,
        "device_type": "Android"
    }
    explanation = service.explain_transaction(sample_tx)
    import json
    print(json.dumps(explanation, indent=2))