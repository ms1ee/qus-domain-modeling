"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute P @ A = L @ U using Gaussian elimination with partial pivoting.

    Works for rectangular matrices. For an m x n input with k = min(m, n):
        L is m x k (unit lower trapezoidal),
        U is k x n (upper trapezoidal),
        P is m x m (permutation matrix).

    Returns:
        (L, U, P)
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU decomposition requires a 2-D matrix.")
    m, n = A.shape
    k = min(m, n)
    tiny = 1e-300

    U = A.copy()
    L = np.zeros((m, k), dtype=float)
    perm = np.arange(m)

    for j in range(k):
        # Partial pivoting: choose the largest magnitude entry in column j.
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        L[j, j] = 1.0
        pivot = U[j, j]
        if abs(pivot) > tiny:
            for i in range(j + 1, m):
                factor = U[i, j] / pivot
                L[i, j] = factor
                U[i, j:] -= factor * U[j, j:]
        # Enforce exact zeros below the pivot.
        U[j + 1:, j] = 0.0

    U = U[:k, :]
    P = np.eye(m)[perm]
    return L, U, P
