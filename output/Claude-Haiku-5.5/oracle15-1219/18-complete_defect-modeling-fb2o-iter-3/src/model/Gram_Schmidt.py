"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np

_TOL = 1e-12


def gram_schmidt(A):
    """Return (Q, R) with A = Q @ R.

    For an m x n matrix A, Q is m x n with orthonormal columns (zero columns
    where A is linearly dependent) and R is n x n upper triangular.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("QR decomposition requires a 2-D matrix.")
    m, n = A.shape
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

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
