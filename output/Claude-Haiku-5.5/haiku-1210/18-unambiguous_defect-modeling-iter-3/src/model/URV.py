"""URV decomposition: A = U @ R @ V.T with U, V orthogonal."""
import numpy as np


def URV_factorization(A):
    """Return (U, R, V) with A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal and R (m x n) is diagonal, so
    the number of non-zero diagonal entries reveals the rank. The
    factorization is computed through the singular value decomposition,
    which is numerically stable and rank-revealing.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV_factorization requires a 2-D matrix")
    m, n = A.shape
    U, s, Vt = np.linalg.svd(A, full_matrices=True)
    R = np.zeros((m, n))
    k = min(m, n)
    R[:k, :k] = np.diag(s)
    V = Vt.T
    return U, R, V
