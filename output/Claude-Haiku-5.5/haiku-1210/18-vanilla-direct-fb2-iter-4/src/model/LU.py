"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Factor a square matrix A so that P @ A = L @ U.

    Returns (L, U, P) where L is unit lower triangular, U is upper
    triangular and P is a permutation matrix.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2 or A.shape[0] != A.shape[1]:
        raise ValueError("LU decomposition requires a square matrix")
    n = A.shape[0]

    U = A.copy()
    L = np.eye(n)
    perm = np.arange(n)

    for k in range(n):
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]
            perm[[k, p]] = perm[[p, k]]
        pivot = U[k, k]
        if pivot == 0.0:
            continue
        for i in range(k + 1, n):
            L[i, k] = U[i, k] / pivot
            U[i, k:] -= L[i, k] * U[k, k:]
            U[i, k] = 0.0

    P = np.eye(n)[perm]
    return L, U, P
