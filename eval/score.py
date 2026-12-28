"""Scoring: top-k precision, average precision, bootstrap interval. Frozen once C1 passes."""
import numpy as np

K = 20


def topk_precision(order, right, k=K):
    """order: pool indices best first; right: boolean array over the pool."""
    return float(right[order[:k]].mean())


def average_precision(order, right):
    r = right[order].astype(np.float64)
    if r.sum() == 0:
        return 0.0
    prec = np.cumsum(r) / (np.arange(len(r)) + 1)
    return float((prec * r).sum() / r.sum())


def bootstrap_ci(values, n=2000, seed=0, level=0.95):
    v = np.asarray(values, dtype=np.float64)
    if len(v) == 0:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    means = v[rng.integers(0, len(v), size=(n, len(v)))].mean(axis=1)
    lo, hi = np.percentile(means, [(1 - level) / 2 * 100, (1 + level) / 2 * 100])
    return float(lo), float(hi)


def summarize(values):
    v = np.asarray(values, dtype=np.float64)
    lo, hi = bootstrap_ci(v)
    return {"mean": float(v.mean()) if len(v) else float("nan"), "lo": lo, "hi": hi, "n": int(len(v))}
