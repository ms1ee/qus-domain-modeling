"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where L is unit lower
    triangular (m x m), U is upper trapezoidal (m x n), and P is a
    permutation matrix (m x m).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2 or A.size == 0:
        raise ValueError("LU decomposition requires a non-empty 2-D matrix.")

    m, n = A.shape
    k = min(m, n)
    U = A
    L = np.eye(m)
    perm = np.arange(m)
    tol = np.finfo(float).eps * max(m, n) * max(1.0, float(np.max(np.abs(A))))

    for j in range(k):
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if abs(U[p, j]) <= tol:
            # Column is numerically zero below the diagonal; nothing to eliminate.
            continue
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]
        for i in range(j + 1, m):
            L[i, j] = U[i, j] / U[j, j]
            U[i, j:] -= L[i, j] * U[j, j:]
            U[i, j] = 0.0

    P = np.eye(m)[perm]
    return L, np.triu(U), P
