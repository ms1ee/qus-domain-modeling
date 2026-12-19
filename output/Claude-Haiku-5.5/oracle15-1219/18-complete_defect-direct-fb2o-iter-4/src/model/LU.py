"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of A with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation matrix.
    For an m x n matrix, L is m x k, U is k x n, P is m x m, with k = min(m, n).
    """
    W = np.array(A, dtype=float, copy=True)
    if W.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = W.shape
    k = min(m, n)
    L = np.zeros((m, k), dtype=float)
    perm = np.arange(m)

    for j in range(k):
        p = j + int(np.argmax(np.abs(W[j:, j])))
        if p != j:
            W[[j, p], :] = W[[p, j], :]
            perm[[j, p]] = perm[[p, j]]
            if j > 0:
                L[[j, p], :j] = L[[p, j], :j]

        pivot = W[j, j]
        if pivot != 0.0:
            for i in range(j + 1, m):
                factor = W[i, j] / pivot
                L[i, j] = factor
                W[i, j:] -= factor * W[j, j:]
                W[i, j] = 0.0

    for j in range(k):
        L[j, j] = 1.0

    U = np.triu(W[:k, :])
    P = np.eye(m)[perm, :]
    return L, U, P
