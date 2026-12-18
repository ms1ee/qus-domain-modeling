"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU decomposition with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where
      - L is an m x m unit lower-triangular matrix,
      - U is an m x n upper-trapezoidal matrix,
      - P is an m x m permutation matrix.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU_factorization expects a 2-D matrix.")
    m, n = A.shape
    if m == 0 or n == 0:
        raise ValueError("LU_factorization requires a non-empty matrix.")

    L = np.eye(m)
    W = A.copy()
    perm = np.arange(m)

    for j in range(min(m, n)):
        # Partial pivoting: choose the largest magnitude entry in column j.
        p = j + int(np.argmax(np.abs(W[j:, j])))
        if p != j:
            W[[j, p], :] = W[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        pivot = W[j, j]
        if pivot != 0.0:
            L[j + 1:, j] = W[j + 1:, j] / pivot
            W[j + 1:, j + 1:] -= np.outer(L[j + 1:, j], W[j, j + 1:])
        W[j + 1:, j] = 0.0

    U = np.triu(W)

    P = np.zeros((m, m))
    P[np.arange(m), perm] = 1.0
    return L, U, P
