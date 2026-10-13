from consumers.feature_store import increment_user_velocity, get_redis_client
import time

def test_sliding_window():
    print("Initializing Redis sliding window test...")
    client = get_redis_client()
    
    # Ping Redis to ensure connection is active
    assert client.ping(), "Redis connection failed!"
    print("Redis connection verified successfully.")
    
    test_user = "user_test_999"
    
    # Simulate rapid transactions
    for i in range(1, 4):
        txn_id = f"txn_sim_{i}"
        velocity = increment_user_velocity(test_user, txn_id, window_seconds=300)
        print(f"Transaction {txn_id} recorded. Current 5-min velocity: {velocity}")
        assert velocity == i, f"Expected velocity {i}, but got {velocity}"
        
    print("\nDay 8 sliding window velocity test passed successfully with zero errors!")

if __name__ == "__main__":
    test_sliding_window()