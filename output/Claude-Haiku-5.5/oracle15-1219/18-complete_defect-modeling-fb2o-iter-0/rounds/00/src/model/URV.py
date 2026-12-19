"""URV decomposition A = U @ R @ V.T with R upper-triangular."""

import numpy as np


def URV_factorization(A):
    """Compute a URV factorization.

    Returns (U, R, V) with U (m x m) and V (n x n) orthogonal, R (m x n)
    upper-triangular (diagonal, holding the singular values in decreasing
    order), such that A = U @ R @ V.T. The singular values make the rank
    of A explicit (rank-revealing form).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    U, s, Vt = np.linalg.svd(A, full_matrices=True)
    R = np.zeros((m, n))
    R[:k, :k] = np.diag(s)
    V = Vt.T
    return U, R, V
