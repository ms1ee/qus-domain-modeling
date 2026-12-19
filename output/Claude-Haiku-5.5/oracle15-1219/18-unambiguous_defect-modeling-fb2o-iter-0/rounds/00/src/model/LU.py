"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute P @ A = L @ U using Gaussian elimination with partial pivoting.

    Works for rectangular matrices as well.
    Returns (L, U, P) where P is the permutation matrix.
    L has shape (m, k) and U has shape (k, n), with k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU_factorization expects a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    L = np.zeros((m, k))
    U = A.copy()
    perm = np.arange(m)

    for j in range(k):
        # Partial pivoting: choose the largest magnitude entry in column j
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        L[j, j] = 1.0
        if U[j, j] != 0.0:
            for i in range(j + 1, m):
                L[i, j] = U[i, j] / U[j, j]
                U[i, :] -= L[i, j] * U[j, :]
                U[i, j] = 0.0

    U = np.triu(U)[:k, :]
    P = np.eye(m)[perm]
    return L, U, P
