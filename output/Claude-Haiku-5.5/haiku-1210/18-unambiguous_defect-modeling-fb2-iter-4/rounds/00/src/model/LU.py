"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of A with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation matrix,
    L is unit lower-trapezoidal (m x k) and U is upper-trapezoidal (k x n),
    with k = min(m, n).
    """
    W = np.array(A, dtype=float, copy=True)
    if W.ndim != 2:
        raise ValueError("LU_factorization expects a 2-D matrix")
    m, n = W.shape
    k = min(m, n)
    L = np.zeros((m, k), dtype=float)
    perm = np.arange(m)

    for j in range(k):
        p = j + int(np.argmax(np.abs(W[j:, j])))
        if p != j:
            W[[j, p], :] = W[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        L[j, j] = 1.0
        pivot = W[j, j]
        if pivot != 0.0 and j + 1 < m:
            factors = W[j + 1:, j] / pivot
            L[j + 1:, j] = factors
            W[j + 1:, j + 1:] -= np.outer(factors, W[j, j + 1:])
        W[j + 1:, j] = 0.0

    U = np.triu(W[:k, :])
    P = np.eye(m)[perm]
    return L, U, P
