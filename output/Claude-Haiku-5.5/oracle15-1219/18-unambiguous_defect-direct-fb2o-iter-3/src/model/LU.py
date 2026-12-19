"""LU decomposition with partial pivoting."""

import numpy as np

EPS = 1e-12


def LU_factorization(A):
    """Compute the LU decomposition with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation
    matrix, L is unit lower triangular and U is upper triangular.
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2:
        raise ValueError("LU_factorization expects a 2-D matrix")
    m, n = U.shape
    L = np.eye(m)
    P = np.eye(m)

    for k in range(min(m, n)):
        # Partial pivoting: choose the row with the largest magnitude in column k.
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]

        if abs(U[k, k]) < EPS:
            # Column is (numerically) zero below the diagonal; nothing to eliminate.
            continue

        for i in range(k + 1, m):
            factor = U[i, k] / U[k, k]
            L[i, k] = factor
            U[i, k:] -= factor * U[k, k:]
            U[i, k] = 0.0

    return L, U, P
