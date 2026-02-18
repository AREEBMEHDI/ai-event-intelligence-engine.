import numpy as np

def generate_embedding(text: str):
    """
    Deterministic mock embedding.
    Same text → same vector.
    Different text → different vector.
    """
    seed = abs(hash(text)) % (10**8)
    np.random.seed(seed)
    return np.random.rand(1536).tolist()


def simple_risk_analysis(text: str):
    text = text.lower()
    if "attack" in text:
        return "high"
    if "fire" in text:
        return "high"
    if "suspicious" in text:
        return "medium"
    return "low"
