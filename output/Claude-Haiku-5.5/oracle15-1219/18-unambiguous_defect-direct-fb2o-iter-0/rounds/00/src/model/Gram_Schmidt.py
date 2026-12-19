"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition of A using modified Gram-Schmidt.

    Requires rows >= columns. Returns (Q, R) with Q of shape m x n
    (orthonormal columns, zero columns for numerically dependent inputs)
    and R of shape n x n upper triangular, such that A = Q @ R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError(
            "Gram-Schmidt QR requires a matrix with rows >= columns "
            f"(got {m} x {n})"
        )

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    tol = 1e-12 * max(1.0, float(np.linalg.norm(A)))

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm_v = float(np.linalg.norm(v))
        if norm_v > tol:
            R[j, j] = norm_v
            Q[:, j] = v / norm_v
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0

    return Q, R
