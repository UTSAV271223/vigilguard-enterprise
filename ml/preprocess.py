import os
import joblib
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline

os.makedirs("ml/artifacts", exist_ok=True)

def preprocess_pipeline(csv_path: str = "ml/data/raw_transactions.csv"):
    print(f"[*] Loading dataset from {csv_path}...")
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"Dataset not found at {csv_path}. Run dataset_generator.py first.")
        
    df = pd.read_csv(csv_path)
    
    # Define feature groups
    numerical_features = ["amount", "user_velocity_5m", "hour_of_day", "night_time", "is_foreign"]
    categorical_features = ["device_type"]
    
    X = df[numerical_features + categorical_features]
    y = df["is_fraud"]
    
    # Train-test split (80% train, 20% validation with stratification to preserve fraud ratio)
    print("[*] Splitting dataset into train (80%) and test (20%) sets...")
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )
    
    # Build Column Transformer for feature scaling & encoding
    preprocessor = ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), numerical_features),
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), categorical_features)
        ]
    )
    
    print("[*] Fitting preprocessing transformations...")
    X_train_transformed = preprocessor.fit_transform(X_train)
    X_test_transformed = preprocessor.transform(X_test)
    
    # Save preprocessor artifact for inference time use in FastAPI gateway
    artifact_path = "ml/artifacts/preprocessor.pkl"
    joblib.dump(preprocessor, artifact_path)
    print(f"[+] Preprocessor pipeline successfully saved to {artifact_path}")
    
    # Save processed arrays for model training on Day 17
    joblib.dump((X_train_transformed, y_train), "ml/artifacts/train_data.pkl")
    joblib.dump((X_test_transformed, y_test), "ml/artifacts/test_data.pkl")
    print("[+] Processed feature arrays exported successfully.")
    
    return X_train_transformed, X_test_transformed, y_train, y_test

if __name__ == "__main__":
    preprocess_pipeline()