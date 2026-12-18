"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np

_EPS = 1e-12


def gram_schmidt(A):
    """Return (Q, R) with A = Q @ R (reduced QR).

    Requires m >= n and full column rank.
    """
    A = np.array(A, dtype=float, copy=True)
    m, n = A.shape
    if m < n:
        raise ValueError(
            f"Gram-Schmidt QR requires rows >= columns, got {m}x{n}"
        )
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()
    for j in range(n):
        norm = float(np.linalg.norm(V[:, j]))
        if norm < _EPS:
            raise ValueError(
                "Gram-Schmidt QR failed: matrix columns are linearly dependent"
            )
        R[j, j] = norm
        Q[:, j] = V[:, j] / norm
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]
    return Q, R
