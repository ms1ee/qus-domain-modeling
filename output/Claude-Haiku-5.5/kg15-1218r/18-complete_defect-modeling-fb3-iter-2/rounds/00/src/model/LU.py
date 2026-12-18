"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of A with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where L is unit lower
    triangular, U is upper triangular and P is a permutation matrix.
    Works for square and rectangular matrices.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU decomposition requires a 2-D matrix")
    m, n = A.shape
    U = A
    L = np.eye(m, dtype=float)
    P = np.eye(m, dtype=float)
    eps = 1e-14

    for k in range(min(m, n)):
        # Partial pivoting: choose the largest magnitude entry in column k.
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            if k > 0:
                L[[k, p], :k] = L[[p, k], :k]

        pivot = U[k, k]
        if abs(pivot) < eps:
            continue

        for i in range(k + 1, m):
            L[i, k] = U[i, k] / pivot
            U[i, k:] -= L[i, k] * U[k, k:]
            U[i, k] = 0.0

    return L, U, P
