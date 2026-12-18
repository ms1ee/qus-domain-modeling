"""LU decomposition with partial pivoting: P @ A = L @ U."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of a square matrix with partial pivoting.

    Returns:
        (L, U, P) where P is a permutation matrix, L is unit lower triangular,
        U is upper triangular, and P @ A = L @ U.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2 or A.shape[0] != A.shape[1]:
        raise ValueError("LU decomposition requires a square 2-D matrix")
    n = A.shape[0]
    if n == 0:
        raise ValueError("matrix is empty")

    P = np.eye(n)
    L = np.zeros((n, n))

    for k in range(n):
        # Partial pivoting: choose the row with the largest absolute pivot.
        p = k + int(np.argmax(np.abs(A[k:, k])))
        if p != k:
            A[[k, p], :] = A[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]

        L[k, k] = 1.0
        if A[k, k] != 0.0:
            for i in range(k + 1, n):
                L[i, k] = A[i, k] / A[k, k]
                A[i, k:] -= L[i, k] * A[k, k:]
        # If the pivot is zero the column below is already zero; L[i, k] stays 0.

    U = np.triu(A)
    return L, U, P
