"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where
      P is an m x m permutation matrix,
      L is m x k lower-unit-triangular (k = min(m, n)),
      U is k x n upper-triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix.")
    m, n = A.shape
    k = min(m, n)

    perm = np.arange(m)
    L = np.zeros((m, k))
    U = A

    for col in range(k):
        # Choose the pivot row with the largest absolute value in this column.
        p = col + int(np.argmax(np.abs(U[col:, col])))
        if p != col:
            U[[col, p], :] = U[[p, col], :]
            L[[col, p], :col] = L[[p, col], :col]
            perm[[col, p]] = perm[[p, col]]

        L[col, col] = 1.0
        pivot = U[col, col]
        if pivot != 0.0:
            for i in range(col + 1, m):
                factor = U[i, col] / pivot
                L[i, col] = factor
                U[i, col:] -= factor * U[col, col:]
        U[col + 1:, col] = 0.0

    P = np.eye(m)[perm]
    return L, U[:k, :].copy(), P
