"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where
    L is unit lower triangular (m x k), U is upper triangular (k x n),
    P is a permutation matrix (m x m), and k = min(m, n).
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("LU_factorization expects a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    U = A.copy()
    L = np.eye(m)
    perm = np.arange(m)

    for j in range(k):
        # Partial pivoting: choose the largest magnitude entry in column j.
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            perm[[j, p]] = perm[[p, j]]
            L[[j, p], :j] = L[[p, j], :j]
        if U[j, j] == 0.0:
            continue
        for i in range(j + 1, m):
            L[i, j] = U[i, j] / U[j, j]
            U[i, :] -= L[i, j] * U[j, :]
            U[i, j] = 0.0

    P = np.eye(m)[perm]
    L = L[:, :k]
    U = U[:k, :]
    return L, U, P
