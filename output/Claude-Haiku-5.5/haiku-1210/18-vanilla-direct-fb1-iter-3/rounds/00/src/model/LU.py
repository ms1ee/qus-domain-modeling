"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where
    L is unit lower triangular (m x m), U is upper echelon (m x n),
    and P is a permutation matrix (m x m).
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    m, n = U.shape
    L = np.zeros((m, m), dtype=float)
    perm = np.arange(m)
    tiny = 1e-14 * max(1.0, float(np.max(np.abs(U))) if U.size else 1.0)

    for k in range(min(m, n)):
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]
            perm[[k, p]] = perm[[p, k]]

        pivot = U[k, k]
        if abs(pivot) < tiny:
            # No usable pivot in this column: leave multipliers at zero.
            U[k + 1:, k] = 0.0
            continue

        if k + 1 < m:
            L[k + 1:, k] = U[k + 1:, k] / pivot
            U[k + 1:, k:] -= np.outer(L[k + 1:, k], U[k, k:])
            U[k + 1:, k] = 0.0

    np.fill_diagonal(L, 1.0)
    P = np.eye(m)[perm]
    return L, np.triu(U), P
