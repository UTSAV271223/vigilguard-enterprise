import numpy as np
from sklearn.metrics import confusion_matrix

class FinancialCostMatrix:
    """
    Enterprise-grade financial cost matrix calculator for fraud detection.
    Balances unmitigated fraud loss against customer friction and support cost.
    """
    def __init__(self, cost_fn: float = 5000.0, cost_fp: float = 150.0):
        self.cost_fn = cost_fn  # False Negative: Unmitigated Fraud Loss
        self.cost_fp = cost_fp  # False Positive: Customer Friction / VIP Blocking Cost
        
    def calculate_sample_weights(self, y_true: np.ndarray) -> np.ndarray:
        """
        Computes cost-sensitive sample weights for model training.
        Fraud instances (y=1) are weighted proportionally to the financial loss ratio.
        """
        weights = np.ones_like(y_true, dtype=float)
        loss_ratio = self.cost_fn / self.cost_fp  # ~33.3x weight multiplier
        weights[y_true == 1] = loss_ratio
        return weights

    def evaluate_financial_loss(self, y_true: np.ndarray, y_pred: np.ndarray) -> dict:
        """
        Calculates exact monetary loss in USD based on confusion matrix outcomes.
        """
        cm = confusion_matrix(y_true, y_pred)
        tn, fp, fn, tp = cm.ravel()
        
        fraud_loss = fn * self.cost_fn
        friction_loss = fp * self.cost_fp
        total_loss = fraud_loss + friction_loss
        
        return {
            "true_negatives": int(tn),
            "false_positives": int(fp),
            "false_negatives": int(fn),
            "true_positives": int(tp),
            "fraud_loss_usd": float(fraud_loss),
            "friction_loss_usd": float(friction_loss),
            "total_financial_loss_usd": float(total_loss)
        }