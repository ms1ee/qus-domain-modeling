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
        raise ValueError("LU factorization requires a 2-D matrix.")
    m, n = A.shape
    k = min(m, n)

    W = A.copy()
    L = np.zeros((m, k), dtype=float)
    perm = np.arange(m)

    for j in range(k):
        # Partial pivoting: choose the largest magnitude entry in column j.
        p = j + int(np.argmax(np.abs(W[j:, j])))
        if p != j:
            W[[j, p], :] = W[[p, j], :]
            perm[[j, p]] = perm[[p, j]]
            if j > 0:
                L[[j, p], :j] = L[[p, j], :j]

        pivot = W[j, j]
        if pivot != 0.0:
            L[j + 1:, j] = W[j + 1:, j] / pivot
            W[j + 1:, j:] -= np.outer(L[j + 1:, j], W[j, j:])
        W[j + 1:, j] = 0.0

    for j in range(k):
        L[j, j] = 1.0

    U = np.triu(W[:k, :])
    P = np.eye(m)[perm]
    return L, U, P
