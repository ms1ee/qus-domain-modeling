"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where
    L is unit lower triangular, U is upper triangular and P is a permutation matrix.
    Works for square matrices (rectangular matrices are also handled in trapezoidal form).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix")
    m, n = A.shape

    U = A
    L = np.eye(m, dtype=float)
    P = np.eye(m, dtype=float)

    for k in range(min(m, n)):
        # Partial pivoting: choose the largest absolute value in column k (rows k..m-1)
        pivot_row = k + int(np.argmax(np.abs(U[k:, k])))
        if pivot_row != k:
            U[[k, pivot_row], :] = U[[pivot_row, k], :]
            P[[k, pivot_row], :] = P[[pivot_row, k], :]
            if k > 0:
                L[[k, pivot_row], :k] = L[[pivot_row, k], :k]

        if U[k, k] == 0.0:
            # Column is zero below (and at) the diagonal; nothing to eliminate.
            continue

        for i in range(k + 1, m):
            factor = U[i, k] / U[k, k]
            L[i, k] = factor
            U[i, k:] -= factor * U[k, k:]
            U[i, k] = 0.0

    return L, U, P
