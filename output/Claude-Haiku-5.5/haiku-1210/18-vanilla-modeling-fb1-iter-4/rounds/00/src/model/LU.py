"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where:
      - L is unit lower triangular with shape (m, m)
      - U is upper trapezoidal with shape (m, n)
      - P is a permutation matrix with shape (m, m)
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix")
    m, n = U.shape
    k = min(m, n)
    L = np.eye(m)
    perm = np.arange(m)

    for j in range(k):
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if U[p, j] == 0.0:
            # Entire column below the diagonal is zero; nothing to eliminate.
            continue
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]
        for i in range(j + 1, m):
            factor = U[i, j] / U[j, j]
            L[i, j] = factor
            U[i, :] -= factor * U[j, :]
            U[i, j] = 0.0

    P = np.eye(m)[perm]
    return L, U, P
