"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where L is unit lower
    triangular (m x m), U is upper triangular (m x n) and P is a
    permutation matrix (m x m).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU_factorization expects a 2-D matrix")
    m, n = A.shape
    U = A.copy()
    L = np.eye(m)
    P = np.eye(m)
    eps = 1e-12

    for k in range(min(m, n)):
        piv = k + int(np.argmax(np.abs(U[k:, k])))
        if abs(U[piv, k]) <= eps:
            # No usable pivot in this column; the column is already (numerically) eliminated.
            continue
        if piv != k:
            U[[k, piv], :] = U[[piv, k], :]
            P[[k, piv], :] = P[[piv, k], :]
            # Swap previously computed multipliers so that L stays consistent.
            L[[k, piv], :k] = L[[piv, k], :k]
        for i in range(k + 1, m):
            L[i, k] = U[i, k] / U[k, k]
            U[i, k:] -= L[i, k] * U[k, k:]
            U[i, k] = 0.0

    return L, U, P
