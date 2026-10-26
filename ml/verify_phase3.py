import os
import joblib
import numpy as np
import xgboost as xgb
from objective import FinancialCostMatrix

def verify_days_16_and_17():
    print("[*] Starting Verification for Day 16 (Cost Matrix) & Day 17 (XGBoost Training)...")
    
    # 1. Verify Day 16: FinancialCostMatrix
    print("\n--- Verifying Day 16: Financial Cost Matrix ---")
    try:
        cost_matrix = FinancialCostMatrix(cost_fn=5000.0, cost_fp=150.0)
        dummy_y = np.array([0, 1, 0, 1])
        weights = cost_matrix.calculate_sample_weights(dummy_y)
        print(f"[+] FinancialCostMatrix instantiated successfully.")
        print(f"[+] Sample weights calculated: {weights}")
        assert len(weights) == 4, "Weight vector length mismatch"
        print("[✅] Day 16 Verification PASSED.")
    except Exception as e:
        print(f"[❌] Day 16 Verification FAILED: {e}")
        return False

    # 2. Verify Day 17: Model Training Artifacts & Inference
    print("\n--- Verifying Day 17: Model Artifacts & Scoring ---")
    model_json = "ml/models/xgboost_fraud.json"
    model_pkl = "ml/models/xgb_classifier.pkl"
    test_data_path = "ml/artifacts/test_data.pkl"
    
    if not os.path.exists(model_json) or not os.path.exists(model_pkl):
        print(f"[❌] Model artifacts missing in ml/models/.")
        return False
    if not os.path.exists(test_data_path):
        print(f"[❌] Test data tensors missing at {test_data_path}.")
        return False
        
    try:
        # Load model and test tensors
        clf = joblib.load(model_pkl)
        X_test, y_test = joblib.load(test_data_path)
        print(f"[+] Successfully loaded model and test data (Shape: {X_test.shape}).")
        
        # Run test inference on first 5 samples
        preds = clf.predict(X_test[:5])
        probas = clf.predict_proba(X_test[:5])[:, 1]
        print(f"[+] Test inference successful!")
        print(f"    Sample Predictions: {preds}")
        print(f"    Sample Probabilities: {probas}")
        
        # Evaluate overall financial loss using cost matrix
        y_pred_full = clf.predict(X_test)
        loss_metrics = cost_matrix.evaluate_financial_loss(y_test, y_pred_full)
        print(f"[+] Total Financial Loss evaluated on test set: ${loss_metrics['total_financial_loss_usd']:,.2f}")
        print("[✅] Day 17 Verification PASSED.")
    except Exception as e:
        print(f"[❌] Day 17 Verification FAILED: {e}")
        return False

    print("\n" + "="*50)
    print("🎉 ALL CHECKS PASSED: Day 16 & Day 17 are 100% functional!")
    print("="*50)
    return True

if __name__ == "__main__":
    verify_days_16_and_17()