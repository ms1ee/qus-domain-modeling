"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation matrix.
    For an m x n input, L is m x r, U is r x n and P is m x m, with r = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("input must be a 2-dimensional matrix")
    m, n = A.shape
    r = min(m, n)

    U = A.copy()
    L = np.zeros((m, r), dtype=float)
    P = np.eye(m, dtype=float)

    for k in range(r):
        # Partial pivoting: choose the largest absolute value in column k.
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]

        L[k, k] = 1.0
        if U[k, k] == 0.0:
            continue

        for i in range(k + 1, m):
            L[i, k] = U[i, k] / U[k, k]
            U[i, :] -= L[i, k] * U[k, :]
            U[i, k] = 0.0

    return L, U[:r, :], P
