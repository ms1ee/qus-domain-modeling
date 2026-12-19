"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute LU decomposition with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation matrix,
    L is unit lower triangular and U is upper triangular.
    Only square matrices are supported.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU decomposition requires a 2-D matrix.")
    m, n = A.shape
    if m != n:
        raise ValueError(f"LU decomposition requires a square matrix, got {m}x{n}.")

    P = np.eye(n)

    for k in range(n):
        # Partial pivoting: choose the row with the largest absolute value in column k.
        pivot_row = k + int(np.argmax(np.abs(A[k:, k])))
        if pivot_row != k:
            A[[k, pivot_row], :] = A[[pivot_row, k], :]
            P[[k, pivot_row], :] = P[[pivot_row, k], :]

        pivot = A[k, k]
        if pivot != 0.0:
            for i in range(k + 1, n):
                A[i, k] = A[i, k] / pivot
                A[i, k + 1:] -= A[i, k] * A[k, k + 1:]

    L = np.tril(A, -1) + np.eye(n)
    U = np.triu(A)
    return L, U, P
