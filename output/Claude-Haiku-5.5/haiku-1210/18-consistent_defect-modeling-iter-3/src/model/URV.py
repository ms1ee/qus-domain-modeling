"""URV decomposition: A = U @ R @ V.T with orthogonal U and V.

The factorization is computed through the singular value decomposition,
so R is an m x n upper-triangular (diagonal) matrix holding the singular
values, and the rank of A is revealed by the number of non-negligible
diagonal entries of R.
"""

import numpy as np


def URV_factorization(A):
    """Return (U, R, V) with A = U @ R @ V.T.

    U is m x m orthogonal, R is m x n upper triangular (diagonal),
    V is n x n orthogonal.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix")
    m, n = A.shape
    U, s, Vt = np.linalg.svd(A, full_matrices=True)
    R = np.zeros((m, n))
    k = min(m, n)
    R[:k, :k] = np.diag(s)
    V = Vt.T
    return U, R, V
