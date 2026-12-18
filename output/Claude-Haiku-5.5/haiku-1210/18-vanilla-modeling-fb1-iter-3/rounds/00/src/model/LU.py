"""LU decomposition with partial pivoting (supports rectangular matrices)."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of A with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where:
      - L is m x k unit lower-trapezoidal (k = min(m, n)),
      - U is k x n upper-trapezoidal,
      - P is an m x m permutation matrix.
    """
    W = np.array(A, dtype=float, copy=True)
    if W.ndim != 2:
        raise ValueError("LU_factorization expects a 2-D matrix")
    m, n = W.shape
    k = min(m, n)
    L = np.zeros((m, k))
    perm = np.arange(m)

    for j in range(k):
        # Partial pivoting: choose the largest magnitude entry in column j.
        p = j + int(np.argmax(np.abs(W[j:, j])))
        if p != j:
            W[[j, p], :] = W[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        pivot = W[j, j]
        if pivot != 0.0:
            L[j + 1:, j] = W[j + 1:, j] / pivot
            W[j + 1:, j:] -= np.outer(L[j + 1:, j], W[j, j:])
        W[j + 1:, j] = 0.0

    for j in range(k):
        L[j, j] = 1.0

    U = np.triu(W[:k, :])
    # Row i of P @ A equals row perm[i] of A.
    P = np.eye(m)[perm]
    return L, U, P
