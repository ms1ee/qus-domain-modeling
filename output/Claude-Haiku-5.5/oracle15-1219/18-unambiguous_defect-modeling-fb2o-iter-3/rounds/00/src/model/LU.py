"""LU decomposition with partial pivoting."""

import numpy as np

_EPS = 1e-12


def LU_factorization(A):
    """
    Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation matrix,
    L is unit lower triangular (m x m) and U is upper trapezoidal (m x n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Matrix must be two-dimensional.")

    m, n = A.shape
    k_max = min(m, n)
    P = np.eye(m)
    L = np.zeros((m, m))

    for k in range(k_max):
        # Partial pivoting: choose the largest absolute value in column k.
        p = k + int(np.argmax(np.abs(A[k:, k])))
        if p != k:
            A[[k, p], :] = A[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]

        pivot = A[k, k]
        if abs(pivot) < _EPS:
            # Column is (numerically) zero below the diagonal; nothing to eliminate.
            continue

        for i in range(k + 1, m):
            L[i, k] = A[i, k] / pivot
            A[i, k:] -= L[i, k] * A[k, k:]

    np.fill_diagonal(L, 1.0)
    U = np.triu(A)
    return L, U, P
