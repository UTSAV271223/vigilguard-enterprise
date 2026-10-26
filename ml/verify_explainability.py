import json
from explainability import FraudExplainabilityService

def test_explainability():
    print("[*] Testing SHAP Explainability Service...")
    service = FraudExplainabilityService()
    
    suspicious_tx = {
        "amount": 8500.0,
        "user_velocity_5m": 14,
        "hour_of_day": 4,
        "night_time": 1,
        "is_foreign": 1,
        "device_type": "Android"
    }
    
    explanation = service.explain_transaction(suspicious_tx)
    
    print("\n" + "="*50)
    print(" SHAP EXPLANATION JSON OUTPUT")
    print("="*50)
    print(json.dumps(explanation, indent=2))
    print("="*50)
    print("[✅] SHAP Explainability Service test passed successfully!")

if __name__ == "__main__":
    test_explainability()