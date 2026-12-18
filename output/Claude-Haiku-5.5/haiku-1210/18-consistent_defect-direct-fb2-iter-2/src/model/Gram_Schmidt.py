"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


_TOL = 1e-12


def gram_schmidt(A):
    """Return (Q, R) with A = Q @ R.

    For an m x n matrix, Q is m x k with orthonormal columns (zero columns
    for linearly dependent inputs) and R is k x n upper trapezoidal,
    where k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    Q = np.zeros((m, k))
    R = np.zeros((k, n))

    for j in range(n):
        v = A[:, j].copy()
        for i in range(min(j, k)):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        if j < k:
            nrm = np.linalg.norm(v)
            R[j, j] = nrm
            if nrm > _TOL:
                Q[:, j] = v / nrm
            else:
                Q[:, j] = 0.0
                R[j, j] = 0.0

    return Q, R
