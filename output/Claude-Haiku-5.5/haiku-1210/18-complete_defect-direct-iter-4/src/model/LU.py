"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of a square matrix with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where L is unit lower
    triangular, U is upper triangular and P is a permutation matrix.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2 or A.shape[0] != A.shape[1]:
        raise ValueError("LU decomposition requires a square matrix")
    n = A.shape[0]

    U = A
    L = np.eye(n)
    P = np.eye(n)

    for k in range(n):
        # Partial pivoting: choose the row with the largest absolute value.
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            # Swap already-computed multipliers of the two rows.
            L[[k, p], :k] = L[[p, k], :k]

        pivot = U[k, k]
        if pivot != 0.0:
            factors = U[k + 1:, k] / pivot
            L[k + 1:, k] = factors
            U[k + 1:, k:] -= np.outer(factors, U[k, k:])
        U[k + 1:, k] = 0.0

    return L, np.triu(U), P
