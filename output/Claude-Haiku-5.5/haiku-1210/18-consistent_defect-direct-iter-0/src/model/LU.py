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
        # Choose the row with the largest absolute pivot candidate.
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]

        if U[k, k] != 0.0:
            factors = U[k + 1:, k] / U[k, k]
            L[k + 1:, k] = factors
            U[k + 1:, :] -= np.outer(factors, U[k, :])

    U = np.triu(U)
    return L, U, P
