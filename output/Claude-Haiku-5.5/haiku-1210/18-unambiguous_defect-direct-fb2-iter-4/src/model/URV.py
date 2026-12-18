"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R upper triangular."""

import numpy as np


def URV_factorization(A):
    """Compute a URV factorization of A (m x n).

    Returns (U, R, V) with U (m x m) and V (n x n) orthogonal, R (m x n)
    upper triangular (diagonal, rank-revealing singular values in decreasing
    order), and A = U @ R @ V.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")
    m, n = A.shape

    U, s, Vt = np.linalg.svd(A, full_matrices=True)
    R = np.zeros((m, n))
    k = min(m, n)
    R[:k, :k] = np.diag(s)
    V = Vt.T
    return U, R, V
