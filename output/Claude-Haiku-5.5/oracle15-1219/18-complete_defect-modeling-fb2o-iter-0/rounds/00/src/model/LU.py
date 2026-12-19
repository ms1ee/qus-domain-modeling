"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    For an m x n matrix A with k = min(m, n), returns (L, U, P) such that
    P @ A = L @ U, where:
      - L is m x k unit lower-triangular (multipliers below the diagonal),
      - U is k x n upper-triangular,
      - P is an m x m permutation matrix.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    U = A.copy()
    L = np.zeros((m, k))
    perm = np.arange(m)

    for j in range(k):
        # Partial pivoting: choose the largest magnitude pivot in column j.
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        L[j, j] = 1.0
        pivot = U[j, j]
        if pivot != 0.0:
            L[j + 1:, j] = U[j + 1:, j] / pivot
            U[j + 1:, j:] -= np.outer(L[j + 1:, j], U[j, j:])
        U[j + 1:, j] = 0.0

    P = np.eye(m)[perm]
    return L, U[:k, :], P
