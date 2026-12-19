"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation
    matrix, L is unit lower triangular (m x k) and U is upper trapezoidal
    (k x n), with k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    U = A
    L = np.zeros((m, m), dtype=float)
    P = np.eye(m, dtype=float)
    scale = max(1.0, float(np.max(np.abs(A)))) if A.size else 1.0
    tol = 1e-12 * scale

    for j in range(k):
        # Partial pivoting: choose the largest entry in column j (rows j..m-1)
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            P[[j, p], :] = P[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]

        L[j, j] = 1.0
        pivot = U[j, j]
        if abs(pivot) < tol:
            # Column is numerically zero below the diagonal; nothing to eliminate.
            U[j + 1:, j] = 0.0
            continue

        for i in range(j + 1, m):
            factor = U[i, j] / pivot
            L[i, j] = factor
            U[i, :] -= factor * U[j, :]
            U[i, j] = 0.0

    L_out = L[:, :k].copy()
    U_out = U[:k, :].copy()
    return L_out, U_out, P
