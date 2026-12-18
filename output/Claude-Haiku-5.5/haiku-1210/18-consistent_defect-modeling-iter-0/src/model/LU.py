import numpy as np


def LU_factorization(A):
    """
    LU decomposition with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation matrix,
    L is unit lower triangular (m x m) and U is upper triangular (m x n).
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2:
        raise ValueError("LU_factorization expects a 2-D matrix")
    m, n = U.shape
    perm = np.arange(m)
    L = np.zeros((m, m), dtype=float)

    for k in range(min(m, n)):
        pivot = k + int(np.argmax(np.abs(U[k:, k])))
        if pivot != k:
            U[[k, pivot], :] = U[[pivot, k], :]
            L[[k, pivot], :k] = L[[pivot, k], :k]
            perm[[k, pivot]] = perm[[pivot, k]]

        if U[k, k] == 0:
            continue

        for i in range(k + 1, m):
            factor = U[i, k] / U[k, k]
            L[i, k] = factor
            U[i, k:] -= factor * U[k, k:]
            U[i, k] = 0.0

    np.fill_diagonal(L, 1.0)
    P = np.eye(m)[perm]
    return L, U, P
