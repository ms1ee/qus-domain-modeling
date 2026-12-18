"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of A with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation
    matrix, L is unit lower triangular (m x min(m, n)) and U is upper
    triangular (min(m, n) x n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU decomposition requires a two-dimensional matrix")
    m, n = A.shape
    r = min(m, n)

    P = np.eye(m)
    L = np.zeros((m, r))
    W = A

    for k in range(r):
        pivot = k + int(np.argmax(np.abs(W[k:, k])))
        if pivot != k:
            W[[k, pivot], :] = W[[pivot, k], :]
            P[[k, pivot], :] = P[[pivot, k], :]
            L[[k, pivot], :k] = L[[pivot, k], :k]

        pivot_value = W[k, k]
        if pivot_value != 0.0:
            for i in range(k + 1, m):
                L[i, k] = W[i, k] / pivot_value
                W[i, k:] -= L[i, k] * W[k, k:]
        L[k, k] = 1.0

    U = np.triu(W[:r, :])
    return L, U, P
