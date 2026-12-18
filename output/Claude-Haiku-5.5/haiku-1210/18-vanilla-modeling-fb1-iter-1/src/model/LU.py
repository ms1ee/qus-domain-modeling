"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of A with partial pivoting.

    Returns (L, U, P) such that P @ A == L @ U, where P is a permutation matrix,
    L is unit lower triangular and U is upper triangular (trapezoidal for
    non-square input).
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = U.shape
    L = np.eye(m)
    perm = np.arange(m)

    for k in range(min(m, n)):
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            # Only the already computed multipliers (columns < k) move with the rows.
            L[[k, p], :k] = L[[p, k], :k]
            perm[[k, p]] = perm[[p, k]]
        if U[k, k] == 0.0:
            continue
        for i in range(k + 1, m):
            L[i, k] = U[i, k] / U[k, k]
            U[i, k:] -= L[i, k] * U[k, k:]
            U[i, k] = 0.0

    P = np.eye(m)[perm]
    return L, U, P
