"""URV decomposition: A = U @ R @ V.T with orthogonal U, V and triangular R."""

import numpy as np


def URV_factorization(A):
    """Compute a URV factorization of A.

    Returns (U, R, V) such that A = U @ R @ V.T, where U (m x m) and
    V (n x n) are orthogonal and R (m x n) is upper triangular.
    The factorization is obtained through the singular value decomposition,
    so R is diagonal (a special case of upper triangular) and reveals the
    numerical rank of A through its nonzero diagonal entries.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")
    m, n = A.shape
    U, s, Vt = np.linalg.svd(A, full_matrices=True)
    k = min(m, n)
    R = np.zeros((m, n), dtype=float)
    R[:k, :k] = np.diag(s)
    V = Vt.T
    return U, R, V
