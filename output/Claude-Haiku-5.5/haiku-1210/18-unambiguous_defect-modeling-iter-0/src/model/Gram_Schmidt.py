"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Return (Q, R) with A = Q @ R.

    Q is m x n with orthonormal columns; a column is set to zero when the
    corresponding column of A is linearly dependent on previous columns.
    R is n x n upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix.")
    m, n = A.shape
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    tol = max(m, n) * np.finfo(float).eps

    for j in range(n):
        v = A[:, j].copy()
        orig = float(np.linalg.norm(v))
        # Modified Gram-Schmidt with one reorthogonalization pass for stability
        for _ in range(2):
            for i in range(j):
                c = float(Q[:, i] @ v)
                R[i, j] += c
                v -= c * Q[:, i]
        nv = float(np.linalg.norm(v))
        if orig == 0.0 or nv <= tol * orig:
            R[j, j] = 0.0
            Q[:, j] = 0.0
        else:
            R[j, j] = nv
            Q[:, j] = v / nv
    return Q, R
