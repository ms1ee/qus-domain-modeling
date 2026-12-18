import numpy as np


def LU_factorization(A):
    """LU decomposition with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where
    L is unit lower triangular (m x m), U is upper triangular (m x n),
    and P is the permutation matrix (m x m).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape
    U = A
    L = np.zeros((m, m), dtype=float)
    perm = np.arange(m)

    for k in range(min(m, n)):
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]
            perm[[k, p]] = perm[[p, k]]
        pivot = U[k, k]
        if pivot != 0.0:
            for i in range(k + 1, m):
                factor = U[i, k] / pivot
                L[i, k] = factor
                U[i, k:] -= factor * U[k, k:]
                U[i, k] = 0.0

    np.fill_diagonal(L, 1.0)
    P = np.eye(m)[perm]
    return L, U, P
