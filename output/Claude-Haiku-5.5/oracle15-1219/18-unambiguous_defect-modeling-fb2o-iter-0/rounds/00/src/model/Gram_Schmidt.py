"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A, tol=1e-12):
    """Reduced QR decomposition: A = Q @ R.

    Q has shape (m, n) with orthonormal columns (zero columns are returned
    for linearly dependent input columns), R has shape (n, n) upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("gram_schmidt expects a 2-D matrix")
    m, n = A.shape
    Q = np.zeros((m, n))
    R = np.zeros((n, n))

    for j in range(n):
        v = A[:, j].copy()
        # Modified Gram-Schmidt with one reorthogonalization pass
        for _ in range(2):
            for i in range(j):
                if np.linalg.norm(Q[:, i]) == 0.0:
                    continue
                coeff = Q[:, i] @ v
                v -= coeff * Q[:, i]
                R[i, j] += coeff
        norm = np.linalg.norm(v)
        R[j, j] = norm
        if norm > tol:
            Q[:, j] = v / norm
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0

    return Q, R
