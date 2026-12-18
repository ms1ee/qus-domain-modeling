"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np

_EPS = 1e-12


def gram_schmidt(A):
    """Compute a reduced QR decomposition with modified Gram-Schmidt.

    Returns (Q, R) with A = Q @ R, Q having orthonormal columns (zero columns
    are returned for linearly dependent input columns) and R upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix.")
    m, n = A.shape
    Q = np.zeros((m, n))
    R = np.zeros((n, n))

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm_v = np.linalg.norm(v)
        R[j, j] = norm_v
        if norm_v > _EPS:
            Q[:, j] = v / norm_v
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0

    return Q, R
