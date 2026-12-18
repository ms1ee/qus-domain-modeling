"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of A with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where
      - P is an m x m permutation matrix,
      - L is m x k unit lower trapezoidal (k = min(m, n)),
      - U is k x n upper trapezoidal.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU_factorization expects a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    U = A
    P = np.eye(m)
    L = np.zeros((m, k))

    for col in range(k):
        # Partial pivoting: choose the largest magnitude entry in this column.
        p = col + int(np.argmax(np.abs(U[col:, col])))
        if p != col:
            U[[col, p], :] = U[[p, col], :]
            P[[col, p], :] = P[[p, col], :]
            if col > 0:
                L[[col, p], :col] = L[[p, col], :col]

        L[col, col] = 1.0
        pivot = U[col, col]
        if pivot != 0.0 and col + 1 < m:
            L[col + 1:, col] = U[col + 1:, col] / pivot
            U[col + 1:, :] -= np.outer(L[col + 1:, col], U[col, :])
            U[col + 1:, col] = 0.0

    U = U[:k, :].copy()
    return L, U, P
