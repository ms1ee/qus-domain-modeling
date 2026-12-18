"""LU decomposition with partial pivoting."""

import numpy as np

_EPS = 1e-12


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A == L @ U, where P is a permutation matrix.
    L is unit lower triangular (m x m), U is upper trapezoidal (m x n).
    Works for square and rectangular matrices.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix.")
    m, n = A.shape
    k = min(m, n)

    U = A
    L = np.zeros((m, m), dtype=float)
    perm = list(range(m))

    for j in range(k):
        # Partial pivoting: choose the largest magnitude entry in column j.
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[j], perm[p] = perm[p], perm[j]

        if abs(U[j, j]) < _EPS:
            # Column is (numerically) zero below the diagonal; nothing to eliminate.
            continue

        for i in range(j + 1, m):
            L[i, j] = U[i, j] / U[j, j]
            U[i, :] -= L[i, j] * U[j, :]
            U[i, j] = 0.0

    for i in range(m):
        L[i, i] = 1.0

    P = np.eye(m, dtype=float)[perm, :]
    return L, U, P
