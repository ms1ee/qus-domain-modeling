"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of A with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation
    matrix, L is unit lower triangular (m x m) and U is upper triangular
    (m x n). Works for rectangular matrices as well.
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2:
        raise ValueError("LU_factorization expects a 2-D matrix")
    m, n = U.shape
    L = np.zeros((m, m), dtype=float)
    perm = np.arange(m)

    for j in range(min(m, n)):
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if U[p, j] == 0.0:
            # Entire column below (and at) the diagonal is zero; nothing to eliminate.
            continue
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]
        for i in range(j + 1, m):
            L[i, j] = U[i, j] / U[j, j]
            U[i, :] -= L[i, j] * U[j, :]
            U[i, j] = 0.0

    L = L + np.eye(m)
    P = np.eye(m)[perm]
    return L, U, P
