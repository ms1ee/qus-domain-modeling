"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of a square matrix with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where L is unit lower
    triangular, U is upper triangular and P is a permutation matrix.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("LU decomposition requires a 2-D matrix")
    n, m = A.shape
    if n != m:
        raise ValueError(f"LU decomposition requires a square matrix, got {n}x{m}")
    if n == 0:
        raise ValueError("matrix is empty")

    U = A.copy()
    L = np.eye(n)
    P = np.eye(n)

    for k in range(n):
        # Partial pivoting: choose the largest magnitude entry in column k
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]

        if U[k, k] == 0.0:
            # Column is zero below (and at) the diagonal; nothing to eliminate
            continue

        for i in range(k + 1, n):
            L[i, k] = U[i, k] / U[k, k]
            U[i, k:] -= L[i, k] * U[k, k:]
            U[i, k] = 0.0

    return L, U, P
