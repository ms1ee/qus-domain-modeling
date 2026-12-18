"""LU decomposition with partial pivoting: P @ A = L @ U."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of a square matrix with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where L is unit lower triangular,
    U is upper triangular and P is a permutation matrix.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU decomposition requires a 2-D matrix.")
    n, m = A.shape
    if n != m:
        raise ValueError(f"LU decomposition requires a square matrix, got {n}x{m}.")

    P = np.eye(n)
    L = np.eye(n)
    U = A

    for k in range(n):
        # Partial pivoting: choose the row with the largest absolute pivot candidate.
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]

        pivot = U[k, k]
        if pivot != 0.0:
            for i in range(k + 1, n):
                L[i, k] = U[i, k] / pivot
                U[i, :] -= L[i, k] * U[k, :]
        # Entries below a zero pivot remain zero; L[i, k] stays 0.

    return L, U, P
