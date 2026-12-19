"""URV decomposition A = U @ R @ V.T."""

import numpy as np


def URV_factorization(A):
    """Compute a URV decomposition A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal, and R (m x n) is diagonal with
    non-negative entries (the singular values), hence upper triangular and
    rank revealing. Returns (U, R, V).
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a two-dimensional matrix.")
    m, n = A.shape

    U, s, Vt = np.linalg.svd(A, full_matrices=True)
    R = np.zeros((m, n))
    k = min(m, n)
    R[:k, :k] = np.diag(s)
    V = Vt.T
    return U, R, V
