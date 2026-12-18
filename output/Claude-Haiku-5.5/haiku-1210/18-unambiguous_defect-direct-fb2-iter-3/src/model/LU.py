"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation matrix,
    L is unit lower triangular and U is upper triangular (trapezoidal if A is
    not square).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape
    U = A.copy()
    L = np.eye(m)
    perm = np.arange(m)
    tiny = np.finfo(float).eps

    for k in range(min(m, n)):
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            perm[[k, p]] = perm[[p, k]]
            if k > 0:
                L[[k, p], :k] = L[[p, k], :k]
        if abs(U[k, k]) < tiny:
            # Column is (numerically) zero below the diagonal; nothing to eliminate.
            continue
        for i in range(k + 1, m):
            L[i, k] = U[i, k] / U[k, k]
            U[i, k:] -= L[i, k] * U[k, k:]
            U[i, k] = 0.0

    U = np.triu(U)
    P = np.eye(m)[perm]
    return L, U, P
