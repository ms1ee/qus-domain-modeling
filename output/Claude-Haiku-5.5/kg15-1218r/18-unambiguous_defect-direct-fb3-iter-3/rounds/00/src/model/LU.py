"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where
      P is an m x m permutation matrix,
      L is an m x k lower-triangular matrix with unit diagonal (k = min(m, n)),
      U is a k x n upper-triangular matrix.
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
        # Partial pivoting: choose the largest magnitude entry in column j.
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        L[j, j] = 1.0
        pivot = U[j, j]
        if pivot == 0.0:
            # Column is (numerically) zero below the diagonal; nothing to eliminate.
            continue
        for i in range(j + 1, m):
            factor = U[i, j] / pivot
            L[i, j] = factor
            U[i, j:] -= factor * U[j, j:]
            U[i, j] = 0.0

    U_out = U[:k, :].copy()
    P = np.eye(m)[perm]
    return L, U_out, P
