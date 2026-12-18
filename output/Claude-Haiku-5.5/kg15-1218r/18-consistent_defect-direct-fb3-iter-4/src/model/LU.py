"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation
    matrix, L is unit lower triangular (m x k) and U is upper triangular
    (k x n), with k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU decomposition requires a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    U = A.copy()
    L = np.zeros((m, k))
    perm = np.arange(m)

    for j in range(k):
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]
        L[j, j] = 1.0
        if U[j, j] != 0.0:
            factor = U[j + 1:, j] / U[j, j]
            L[j + 1:, j] = factor
            U[j + 1:, j:] -= np.outer(factor, U[j, j:])
        # If the pivot is zero the whole column below is zero already.

    U = np.triu(U[:k, :])
    P = np.eye(m)[perm]
    return L, U, P
