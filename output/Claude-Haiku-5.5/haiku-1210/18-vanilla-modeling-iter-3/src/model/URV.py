"""URV decomposition: A = U @ R @ V.T with U and V orthogonal and R upper triangular."""

import numpy as np


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    The factorization is computed via the singular value decomposition, so R is a
    rectangular diagonal (hence upper-triangular) matrix holding the singular values.
    The number of nonzero diagonal entries of R equals the rank of A.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV_factorization expects a two-dimensional matrix.")
    m, n = A.shape

    U_full, s, Vt = np.linalg.svd(A, full_matrices=True)
    R = np.zeros((m, n), dtype=float)
    k = min(m, n)
    R[:k, :k] = np.diag(s)
    V = Vt.T
    return U_full, R, V
