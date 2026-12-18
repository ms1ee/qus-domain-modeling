"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where L is unit lower
    triangular, U is upper triangular and P is a permutation matrix.
    A must be a square 2-D matrix.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2 or A.shape[0] != A.shape[1]:
        raise ValueError("LU factorization requires a square 2-D matrix")
    n = A.shape[0]

    U = A
    L = np.eye(n)
    P = np.eye(n)
    tol = 1e-12 * max(1.0, float(np.max(np.abs(A))) if n > 0 else 1.0)

    for k in range(n):
        pivot = k + int(np.argmax(np.abs(U[k:, k])))
        if pivot != k:
            U[[k, pivot], :] = U[[pivot, k], :]
            P[[k, pivot], :] = P[[pivot, k], :]
            L[[k, pivot], :k] = L[[pivot, k], :k]

        if abs(U[k, k]) <= tol:
            # Column is (numerically) zero below the diagonal; nothing to eliminate.
            U[k + 1:, k] = 0.0
            continue

        for i in range(k + 1, n):
            factor = U[i, k] / U[k, k]
            L[i, k] = factor
            U[i, k:] -= factor * U[k, k:]
            U[i, k] = 0.0

    U = np.triu(U)
    return L, U, P
