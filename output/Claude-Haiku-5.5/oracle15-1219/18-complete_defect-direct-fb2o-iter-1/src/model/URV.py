"""URV decomposition: A = U @ R @ V.T with orthogonal U, V and R upper triangular."""

import numpy as np


def URV_factorization(A):
    """Compute a URV factorization of A.

    The factorization is computed from the singular value decomposition, so
    R is a rectangular diagonal (hence upper triangular) matrix containing the
    singular values in non-increasing order, and the rank of A is revealed by
    its nonzero diagonal entries.

    Args:
        A: numpy float array of shape (m, n).

    Returns:
        (U, R, V) with U orthogonal (m, m), R upper triangular (m, n) and
        V orthogonal (n, n), such that A = U @ R @ V.T.
    """
    A = np.asarray(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")
    m, n = A.shape

    U, s, Vh = np.linalg.svd(A, full_matrices=True)
    V = Vh.T

    R = np.zeros((m, n))
    k = min(m, n)
    R[:k, :k] = np.diag(s[:k])
    return U, R, V
