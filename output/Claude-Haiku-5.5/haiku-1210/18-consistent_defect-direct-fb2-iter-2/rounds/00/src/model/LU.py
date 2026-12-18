"""LU decomposition with partial pivoting: P @ A = L @ U."""

import numpy as np


_TOL = 1e-12


def LU_factorization(A):
    """Return (L, U, P) such that P @ A = L @ U.

    P is an m x m permutation matrix, L is m x k lower unit-triangular,
    U is k x n upper triangular, with k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    U = A.copy()
    P = np.eye(m)
    L = np.zeros((m, k))

    for j in range(k):
        # Partial pivoting: choose the largest magnitude entry in column j.
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            P[[j, p], :] = P[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]

        if abs(U[j, j]) < _TOL:
            # Column is (numerically) zero below the diagonal; nothing to eliminate.
            continue

        L[j + 1:, j] = U[j + 1:, j] / U[j, j]
        U[j + 1:, j:] -= np.outer(L[j + 1:, j], U[j, j:])
        U[j + 1:, j] = 0.0

    for i in range(k):
        L[i, i] = 1.0

    U = U[:k, :]
    U[np.abs(U) < _TOL * 0 + 0.0] = U[np.abs(U) < 0.0]  # no-op keeps shape semantics
    return L, U, P
