"""LU decomposition with partial pivoting: P @ A = L @ U."""

import numpy as np


_EPS = 1e-12


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where L is unit lower
    triangular, U is upper triangular (echelon form for non-square input)
    and P is a permutation matrix.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU decomposition requires a 2-D matrix.")
    m, n = A.shape

    U = A
    P = np.eye(m)
    L = np.eye(m)

    for k in range(min(m, n)):
        # Partial pivoting: choose the row with the largest absolute value.
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]

        pivot = U[k, k]
        if abs(pivot) < _EPS:
            # No elimination needed in this column (zero/near-zero pivot).
            continue

        for i in range(k + 1, m):
            L[i, k] = U[i, k] / pivot
            U[i, :] -= L[i, k] * U[k, :]
            U[i, k] = 0.0

    return L, U, P
