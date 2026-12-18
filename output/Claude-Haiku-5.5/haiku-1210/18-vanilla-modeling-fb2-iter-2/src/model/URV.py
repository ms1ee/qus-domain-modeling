"""URV decomposition: A = U @ R @ V.T with orthogonal U, V and R upper triangular.

The factorization is computed through the singular value decomposition, so R is
a (rectangular) diagonal matrix holding the singular values, which is upper
triangular and reveals the rank of A.
"""

import numpy as np


def URV_factorization(A):
    """Return (U, R, V) with A = U @ R @ V.T.

    U is m x m orthogonal, V is n x n orthogonal, R is m x n upper triangular.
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
