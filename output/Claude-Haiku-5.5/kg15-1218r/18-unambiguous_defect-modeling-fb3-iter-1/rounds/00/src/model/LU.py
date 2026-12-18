"""LU decomposition with partial pivoting."""

import numpy as np


def _as_2d_float(A):
    arr = np.asarray(A, dtype=float)
    if arr.ndim != 2:
        raise ValueError("Input must be a two-dimensional matrix.")
    return arr


def LU_factorization(A):
    """Compute P A = L U using Gaussian elimination with partial pivoting.

    Returns:
        (L, U, P): L is m x k unit lower-trapezoidal, U is k x n upper
        triangular, P is an m x m permutation matrix, where k = min(m, n).
        Satisfies P @ A = L @ U.
    """
    A = _as_2d_float(A).copy()
    m, n = A.shape
    k = min(m, n)
    U = A.copy()
    L = np.zeros((m, k))
    perm = np.arange(m)

    scale = max(float(np.max(np.abs(A))) if A.size else 0.0, 1.0)
    tol = max(m, n) * np.finfo(float).eps * scale

    for j in range(k):
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        L[j, j] = 1.0
        pivot = U[j, j]
        if abs(pivot) <= tol:
            U[j + 1:, j] = 0.0
            continue

        factors = U[j + 1:, j] / pivot
        L[j + 1:, j] = factors
        U[j + 1:, j:] -= np.outer(factors, U[j, j:])
        U[j + 1:, j] = 0.0

    U_out = np.triu(U[:k, :])
    P = np.eye(m)[perm]
    return L, U_out, P
