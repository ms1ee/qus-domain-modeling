"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""
import numpy as np


def gram_schmidt(A):
    """Reduced QR decomposition A = Q @ R for matrices with m >= n and
    linearly independent columns. Returns (Q, R) with Q m x n, R n x n."""
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("gram_schmidt expects a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)
    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm_v = np.linalg.norm(v)
        scale = max(1.0, np.linalg.norm(A[:, j]))
        if norm_v <= 1e-12 * scale:
            raise ValueError(
                f"columns are linearly dependent (column {j + 1}); "
                "Gram-Schmidt QR cannot continue"
            )
        R[j, j] = norm_v
        Q[:, j] = v / norm_v
    return Q, R
