"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition A = Q @ R.

    A must have full column rank and rows >= columns.
    Returns Q (m x n, orthonormal columns) and R (n x n, upper triangular).
    """
    V = np.array(A, dtype=float, copy=True)
    if V.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = V.shape
    if n > m:
        raise ValueError("Gram-Schmidt requires rows >= columns")

    scale = max(1.0, float(np.linalg.norm(V)))
    eps = 1e-12 * scale

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    for j in range(n):
        norm_v = float(np.linalg.norm(V[:, j]))
        if norm_v <= eps:
            raise ValueError(
                "columns are linearly dependent; Gram-Schmidt QR is not defined"
            )
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]
    return Q, R
