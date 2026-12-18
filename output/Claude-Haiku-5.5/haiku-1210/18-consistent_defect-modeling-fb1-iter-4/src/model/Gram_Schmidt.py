"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np

_TOL = 1e-12


def gram_schmidt(A):
    """Return (Q, R) with A = Q @ R.

    Q has orthonormal columns for linearly independent input columns
    (zero columns for numerically dependent ones); R is upper triangular.
    """
    V = np.array(A, dtype=float, copy=True)
    if V.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = V.shape
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    for j in range(n):
        norm = np.linalg.norm(V[:, j])
        if norm > _TOL:
            R[j, j] = norm
            Q[:, j] = V[:, j] / norm
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]
    return Q, R
