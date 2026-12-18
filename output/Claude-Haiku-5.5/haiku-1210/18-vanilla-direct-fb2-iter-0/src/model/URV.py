"""URV decomposition: A = U @ R @ V.T."""

import numpy as np


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal, and R (m x n) is upper
    triangular (diagonal, holding the singular values, with zeros elsewhere).
    The factorization is obtained from the orthogonal singular value
    decomposition, which yields a rank-revealing R.

    Returns (U, R, V).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix.")
    m, n = A.shape
    U, s, Vh = np.linalg.svd(A, full_matrices=True)
    R = np.zeros((m, n), dtype=float)
    k = min(m, n)
    R[:k, :k] = np.diag(s)
    V = Vh.T
    return U, R, V
