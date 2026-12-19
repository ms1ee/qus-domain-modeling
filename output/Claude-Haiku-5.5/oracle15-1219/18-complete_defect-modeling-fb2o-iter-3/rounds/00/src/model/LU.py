"""LU decomposition with partial pivoting: P @ A = L @ U."""

import numpy as np

_EPS = 1e-12


def LU_factorization(A):
    """Return (L, U, P) such that P @ A = L @ U.

    L is m x k (unit lower trapezoidal), U is k x n (upper trapezoidal),
    P is an m x m permutation matrix, where k = min(m, n).
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("LU decomposition requires a 2-D matrix.")
    m, n = A.shape
    k = min(m, n)

    U = A.copy()
    L = np.zeros((m, k))
    perm = np.arange(m)

    for j in range(k):
        # Partial pivoting: choose the largest magnitude pivot in column j.
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        L[j, j] = 1.0
        pivot = U[j, j]
        if abs(pivot) < _EPS:
            # Column is (numerically) zero below the diagonal; nothing to eliminate.
            for i in range(j + 1, m):
                L[i, j] = 0.0
            continue

        for i in range(j + 1, m):
            L[i, j] = U[i, j] / pivot
            U[i, :] -= L[i, j] * U[j, :]
            U[i, j] = 0.0

    U = U[:k, :]
    P = np.eye(m)[perm]
    return L, U, P
