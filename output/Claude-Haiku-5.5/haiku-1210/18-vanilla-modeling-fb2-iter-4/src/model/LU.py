"""LU decomposition with partial pivoting: P @ A = L @ U."""

import numpy as np


def _as_matrix(A):
    arr = np.asarray(A, dtype=float)
    if arr.ndim != 2 or arr.size == 0:
        raise ValueError("A must be a non-empty 2-D matrix")
    return arr


def LU_factorization(A):
    """Return (L, U, P) with P @ A = L @ U.

    L is unit lower-trapezoidal (m x k), U is upper-trapezoidal (k x n),
    P is an m x m permutation matrix, where k = min(m, n).
    """
    A = _as_matrix(A)
    m, n = A.shape
    k = min(m, n)

    U = A.copy()
    L = np.zeros((m, k))
    perm = np.arange(m)

    for j in range(k):
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        pivot = U[j, j]
        if pivot != 0.0:
            L[j + 1:, j] = U[j + 1:, j] / pivot
            U[j + 1:, j:] -= np.outer(L[j + 1:, j], U[j, j:])
        U[j + 1:, j] = 0.0
        L[j, j] = 1.0

    U_factor = U[:k, :].copy()
    P = np.zeros((m, m))
    P[np.arange(m), perm] = 1.0
    return L, U_factor, P
