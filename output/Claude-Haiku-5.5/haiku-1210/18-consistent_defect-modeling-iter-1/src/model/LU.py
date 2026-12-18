"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where
      - P is a permutation matrix (m x m),
      - L is unit lower-triangular (m x k),
      - U is upper-triangular (k x n),
    with k = min(m, n).
    """
    W = np.array(A, dtype=float, copy=True)
    if W.ndim != 2:
        raise ValueError("LU_factorization expects a 2-D matrix")
    m, n = W.shape
    k = min(m, n)

    P = np.eye(m)
    L = np.zeros((m, k))

    for j in range(k):
        # Partial pivoting: choose the largest magnitude entry in column j.
        pivot = j + int(np.argmax(np.abs(W[j:, j])))
        if pivot != j:
            W[[j, pivot], :] = W[[pivot, j], :]
            P[[j, pivot], :] = P[[pivot, j], :]
            L[[j, pivot], :j] = L[[pivot, j], :j]

        if W[j, j] != 0.0:
            L[j + 1:, j] = W[j + 1:, j] / W[j, j]
            W[j + 1:, j + 1:] -= np.outer(L[j + 1:, j], W[j, j + 1:])
        W[j + 1:, j] = 0.0

    for j in range(k):
        L[j, j] = 1.0

    U = np.triu(W[:k, :])
    return L, U, P
