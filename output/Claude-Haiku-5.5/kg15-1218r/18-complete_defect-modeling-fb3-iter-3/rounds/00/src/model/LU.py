"""LU decomposition with partial pivoting.

Computes P @ A = L @ U for a general m x n matrix, where
L is unit lower triangular (m x m), U is upper trapezoidal (m x n)
and P is a permutation matrix (m x m).
"""

import numpy as np


_TOLERANCE = 1e-12


def LU_factorization(A):
    """Return (L, U, P) such that P @ A = L @ U.

    Args:
        A: array-like matrix of shape (m, n).

    Returns:
        L: unit lower triangular numpy array, shape (m, m).
        U: upper trapezoidal numpy array, shape (m, n).
        P: permutation numpy array, shape (m, m).
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2:
        raise ValueError("LU decomposition requires a two-dimensional matrix.")
    m, n = U.shape
    L = np.eye(m)
    P = np.eye(m)

    r = 0  # current pivot row
    for k in range(min(m, n)):
        if r >= m:
            break
        # Partial pivoting: choose the largest magnitude entry in column k.
        p = r + int(np.argmax(np.abs(U[r:, k])))
        if abs(U[p, k]) < _TOLERANCE:
            # No pivot in this column; L keeps its identity column.
            continue
        if p != r:
            U[[r, p], :] = U[[p, r], :]
            P[[r, p], :] = P[[p, r], :]
            if r > 0:
                L[[r, p], :r] = L[[p, r], :r]

        for i in range(r + 1, m):
            L[i, r] = U[i, k] / U[r, k]
            U[i, :] -= L[i, r] * U[r, :]
            U[i, k] = 0.0
        r += 1

    return L, U, P
