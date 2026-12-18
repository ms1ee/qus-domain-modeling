"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation
    matrix, L is unit lower-trapezoidal (m x k) and U is upper-trapezoidal
    (k x n), with k = min(m, n).
    """
    W = np.array(A, dtype=float, copy=True)
    if W.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    m, n = W.shape
    k = min(m, n)

    perm = np.arange(m)
    L = np.zeros((m, k))

    for j in range(k):
        # Partial pivoting: choose the largest magnitude entry in column j
        p = j + int(np.argmax(np.abs(W[j:, j])))
        if p != j:
            W[[j, p], :] = W[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        L[j, j] = 1.0
        pivot = W[j, j]
        if pivot == 0.0:
            # Column is zero below the diagonal; nothing to eliminate.
            continue

        for i in range(j + 1, m):
            factor = W[i, j] / pivot
            L[i, j] = factor
            W[i, j:] -= factor * W[j, j:]
            W[i, j] = 0.0

    U = np.triu(W[:k, :])
    P = np.eye(m)[perm]
    return L, U, P
