"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np

_TOL = 1e-12


def gram_schmidt(A):
    """Compute the reduced QR decomposition A = Q @ R.

    Q has shape (m, k) and R has shape (k, n) with k = min(m, n).
    Columns of Q corresponding to numerically zero residuals are left zero
    (rank-deficient input).
    """
    A = np.asarray(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("QR decomposition requires a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    Q = np.zeros((m, k))
    R = np.zeros((k, n))

    for j in range(n):
        v = A[:, j].copy()
        for i in range(min(j, k)):
            r = Q[:, i] @ v
            R[i, j] = r
            v -= r * Q[:, i]
        if j < k:
            norm = float(np.linalg.norm(v))
            R[j, j] = norm
            if norm > _TOL:
                Q[:, j] = v / norm
        else:
            # Columns beyond the row count are fully expressed by Q's columns.
            pass

    return Q, R
