"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting of a square matrix.

    Returns (L, U, P) such that P @ A = L @ U, where L is unit lower
    triangular, U is upper triangular and P is a permutation matrix.
    Raises ValueError if A is not a square 2-D matrix.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2 or A.shape[0] != A.shape[1]:
        raise ValueError("LU decomposition requires a square 2-D matrix, "
                         f"got shape {A.shape}")
    n = A.shape[0]

    U = A.copy()
    L = np.eye(n)
    perm = np.arange(n)

    for k in range(n - 1):
        # Partial pivoting: choose the largest magnitude entry in column k.
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]
            perm[[k, p]] = perm[[p, k]]

        if U[k, k] != 0.0:
            for i in range(k + 1, n):
                L[i, k] = U[i, k] / U[k, k]
                U[i, k:] -= L[i, k] * U[k, k:]
                U[i, k] = 0.0
        # If the pivot is zero the column below is already zero; nothing to eliminate.

    U = np.triu(U)
    P = np.eye(n)[perm]
    return L, U, P
