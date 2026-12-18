"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """
    Compute the LU factorization with partial pivoting of matrix A.

    Returns (L, U, P) such that P @ A = L @ U, where:
      - P is an m x m permutation matrix,
      - L is an m x m unit lower-triangular matrix,
      - U is an m x n upper-triangular (upper-trapezoidal) matrix.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix.")
    m, n = A.shape

    U = A
    L = np.eye(m, dtype=float)
    P = np.eye(m, dtype=float)

    for k in range(min(m, n)):
        # Choose the pivot row with the largest absolute value in column k.
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            if k > 0:
                L[[k, p], :k] = L[[p, k], :k]

        if U[k, k] == 0.0:
            # Column is zero below (and at) the diagonal; nothing to eliminate.
            continue

        for i in range(k + 1, m):
            L[i, k] = U[i, k] / U[k, k]
            U[i, :] -= L[i, k] * U[k, :]
            U[i, k] = 0.0

    return L, U, P
