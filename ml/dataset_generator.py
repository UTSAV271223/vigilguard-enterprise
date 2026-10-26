import os
import numpy as np
import pandas as pd
from datetime import datetime, timedelta

# Ensure ml directory exists
os.makedirs("ml/data", exist_ok=True)

def generate_fraud_dataset(num_samples: int = 50000) -> pd.DataFrame:
    print(f"[*] Generating synthetic enterprise financial dataset ({num_samples} records)...")
    
    np.random.seed(42)
    
    # 1. User IDs & Baselines
    user_ids = [f"usr_{np.random.randint(1000, 9999)}" for _ in range(num_samples)]
    
    # 2. Transaction Amounts (Log-normal distribution simulating real transactions)
    amounts = np.random.lognormal(mean=3.5, sigma=1.2, size=num_samples)
    amounts = np.round(amounts, 2)
    
    # 3. Redis Sliding Window Velocity (5-min request count)
    # Fraudsters tend to burst requests rapidly
    velocities = np.random.poisson(lam=1.2, size=num_samples)
    
    # 4. Temporal Features
    hours = np.random.randint(0, 24, size=num_samples)
    # Night hours (02:00 - 05:00) carry higher risk
    night_time = np.where((hours >= 2) & (hours <= 5), 1, 0)
    
    # 5. Geolocation & Device Risk
    device_types = np.random.choice(["iOS", "Android", "Windows", "MacOS", "Linux"], size=num_samples, p=[0.35, 0.40, 0.15, 0.08, 0.02])
    is_foreign = np.random.choice([0, 1], size=num_samples, p=[0.85, 0.15])
    
    # 6. Construct Target Variable (Fraud Label: ~1.5% base fraud rate)
    # Fraud probability increases with high amount, high velocity, night hours, and foreign IP
    fraud_logits = (
        -4.5 
        + (np.log(amounts + 1) * 0.35) 
        + (velocities * 0.60) 
        + (night_time * 0.80) 
        + (is_foreign * 1.20)
        + np.random.normal(0, 0.5, size=num_samples)
    )
    
    # Sigmoid function to convert logits to probabilities
    probabilities = 1 / (1 + np.exp(-fraud_logits))
    is_fraud = np.random.binomial(1, probabilities)
    
    df = pd.DataFrame({
        "user_id": user_ids,
        "amount": amounts,
        "user_velocity_5m": velocities,
        "hour_of_day": hours,
        "night_time": night_time,
        "device_type": device_types,
        "is_foreign": is_foreign,
        "is_fraud": is_fraud
    })
    
    # Introduce deliberate extreme anomalies (negative test cases & high-value fraud)
    df.loc[0:10, "amount"] = np.random.uniform(5000, 15000, size=11)
    df.loc[0:10, "is_fraud"] = 1
    
    output_path = "ml/data/raw_transactions.csv"
    df.to_csv(output_path, index=False)
    print(f"[+] Dataset successfully generated and saved to {output_path}")
    print(f"[*] Total Records: {len(df)} | Fraud Cases: {df['is_fraud'].sum()} ({df['is_fraud'].mean()*100:.2f}%)")
    return df

if __name__ == "__main__":
    generate_fraud_dataset()