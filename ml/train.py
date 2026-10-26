import os
import joblib
import numpy as np
import xgboost as xgb
from sklearn.metrics import classification_report
from objective import FinancialCostMatrix

# Ensure models directory exists
os.makedirs("ml/models", exist_ok=True)

def train_cost_sensitive_model():
    print("[*] Loading processed feature tensors from Day 15...")
    if not os.path.exists("ml/artifacts/train_data.pkl") or not os.path.exists("ml/artifacts/test_data.pkl"):
        raise FileNotFoundError("Training data artifacts not found. Run preprocess.py first.")
        
    X_train, y_train = joblib.load("ml/artifacts/train_data.pkl")
    X_test, y_test = joblib.load("ml/artifacts/test_data.pkl")
    
    print(f"[*] Training Set Shape: {X_train.shape} | Test Set Shape: {X_test.shape}")
    
    # Initialize Financial Cost Matrix (FN: $5,000 | FP: $150)
    cost_matrix = FinancialCostMatrix(cost_fn=5000.0, cost_fp=150.0)
    
    print("[*] Calculating cost-sensitive sample weights...")
    sample_weights = cost_matrix.calculate_sample_weights(y_train)
    
    # Initialize XGBoost Classifier
    clf = xgb.XGBClassifier(
        n_estimators=150,
        max_depth=6,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        random_state=42,
        eval_metric="logloss"
    )
    
    print("[*] Training XGBoost Classifier with cost-sensitive objective...")
    clf.fit(
        X_train, 
        y_train, 
        sample_weight=sample_weights,
        eval_set=[(X_test, y_test)],
        verbose=True
    )
    
    # Evaluate model on test set using cost matrix
    print("[*] Evaluating financial loss on test set...")
    y_pred = clf.predict(X_test)
    
    loss_metrics = cost_matrix.evaluate_financial_loss(y_test, y_pred)
    
    print("\n" + "="*50)
    print(" FINANCIAL COST MATRIX EVALUATION REPORT")
    print("="*50)
    print(f" True Negatives (Correct Approvals) : {loss_metrics['true_negatives']}")
    print(f" False Positives (Customer Friction): {loss_metrics['false_positives']}  (Cost: $150 ea)")
    print(f" False Negatives (Uncaught Fraud)   : {loss_metrics['false_negatives']}  (Cost: $5,000 ea)")
    print(f" True Positives (Blocked Fraud)     : {loss_metrics['true_positives']}")
    print("-" * 50)
    print(f" Unmitigated Fraud Loss             : ${loss_metrics['fraud_loss_usd']:,.2f}")
    print(f" Customer Friction Loss             : ${loss_metrics['friction_loss_usd']:,.2f}")
    print(f" TOTAL FINANCIAL LOSS               : ${loss_metrics['total_financial_loss_usd']:,.2f}")
    print("="*50 + "\n")
    
    print(classification_report(y_test, y_pred))
    
    # Export trained model artifacts
    model_path = "ml/models/xgboost_fraud.json"
    clf.save_model(model_path)
    joblib.dump(clf, "ml/models/xgb_classifier.pkl")
    print(f"[+] XGBoost model successfully exported to {model_path}")

if __name__ == "__main__":
    train_cost_sensitive_model()