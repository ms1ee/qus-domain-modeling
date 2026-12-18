"""LU decomposition with partial pivoting."""

import numpy as np

_EPS = 1e-12


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation
    matrix, L is unit lower triangular and U is upper triangular (echelon
    form for non-square input).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    m, n = A.shape
    U = A
    L = np.eye(m)
    P = np.eye(m)

    for k in range(min(m, n)):
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if abs(U[p, k]) < _EPS:
            # No usable pivot in this column; leave it as is.
            U[k:, k] = 0.0
            continue
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            if k > 0:
                L[[k, p], :k] = L[[p, k], :k]
        for i in range(k + 1, m):
            if abs(U[k, k]) < _EPS:
                break
            factor = U[i, k] / U[k, k]
            L[i, k] = factor
            U[i, :] -= factor * U[k, :]
            U[i, k] = 0.0

    U[np.abs(U) < _EPS] = 0.0
    return L, U, P
