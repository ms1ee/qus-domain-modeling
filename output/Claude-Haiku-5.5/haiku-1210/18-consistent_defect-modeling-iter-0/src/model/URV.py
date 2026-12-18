import numpy as np


def URV_factorization(A):
    """
    URV decomposition: A = U @ R @ V.T

    U (m x m) and V (n x n) are orthogonal and R (m x n) is upper triangular
    (diagonal, holding the singular values). Computed via singular value
    decomposition, which yields a rank-revealing factorization.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix")
    m, n = A.shape

    U, S, Vt = np.linalg.svd(A, full_matrices=True)
    R = np.zeros((m, n), dtype=float)
    k = min(m, n)
    R[np.arange(k), np.arange(k)] = S
    V = Vt.T
    return U, R, V
