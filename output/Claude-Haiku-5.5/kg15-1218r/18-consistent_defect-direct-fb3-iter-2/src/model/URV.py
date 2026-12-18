"""URV decomposition A = U R V^T with orthogonal U and V and R = [diag(s) 0; 0 0]."""

import numpy as np


def URV_factorization(A):
    """Compute the URV factorization A = U @ R @ V.T.

    The orthogonal factors U (m x m) and V (n x n) are obtained from the
    singular value decomposition, so R is a (rectangular) diagonal matrix
    holding the singular values, which is upper triangular in the
    generalized sense used by URV.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    U : ndarray, shape (m, m), orthogonal
    R : ndarray, shape (m, n), upper triangular (diagonal)
    V : ndarray, shape (n, n), orthogonal
    """
    M = np.array(A, dtype=float, copy=True)
    if M.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = M.shape

    U, s, Vt = np.linalg.svd(M, full_matrices=True)
    k = min(m, n)
    R = np.zeros((m, n), dtype=float)
    R[:k, :k] = np.diag(s)
    V = Vt.T.copy()
    return U, R, V
