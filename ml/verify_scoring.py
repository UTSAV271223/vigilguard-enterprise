from scoring import FraudScoringEngine

def test_engine():
    engine = FraudScoringEngine()
    
    test_cases = [
        {"name": "Normal User Tx", "data": {"amount": 50.0, "user_velocity_5m": 1, "hour_of_day": 10, "night_time": 0, "is_foreign": 0, "device_type": "iOS"}},
        {"name": "High Velocity Burst (Rule)", "data": {"amount": 100.0, "user_velocity_5m": 20, "hour_of_day": 3, "night_time": 1, "is_foreign": 1, "device_type": "Android"}},
        {"name": "High Value Tx (Rule)", "data": {"amount": 12000.0, "user_velocity_5m": 2, "hour_of_day": 12, "night_time": 0, "is_foreign": 0, "device_type": "Windows"}},
    ]
    
    print("\n" + "="*50)
    print(" HYBRID SCORING ENGINE TEST SUITE")
    print("="*50)
    for case in test_cases:
        res = engine.evaluate_transaction(case["data"])
        print(f"[{case['name']}] Decision: {res['decision']} | Risk Score: {res['risk_score']} | Rule: {res['triggered_rule']}")
    print("="*50)

if __name__ == "__main__":
    test_engine()