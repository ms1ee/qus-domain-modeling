"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU decomposition with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation matrix,
    L is unit lower triangular and U is upper triangular.

    Raises ValueError if A is not a square matrix.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2 or A.shape[0] != A.shape[1]:
        raise ValueError("LU decomposition requires a square matrix")

    n = A.shape[0]
    U = A
    L = np.eye(n)
    P = np.eye(n)

    for k in range(n):
        # Partial pivoting: choose the row with the largest absolute value in column k
        pivot_row = k + int(np.argmax(np.abs(U[k:, k])))
        if pivot_row != k:
            U[[k, pivot_row], :] = U[[pivot_row, k], :]
            P[[k, pivot_row], :] = P[[pivot_row, k], :]
            if k > 0:
                L[[k, pivot_row], :k] = L[[pivot_row, k], :k]

        if U[k, k] == 0.0:
            # Singular column: no elimination needed below the pivot
            continue

        for i in range(k + 1, n):
            L[i, k] = U[i, k] / U[k, k]
            U[i, :] -= L[i, k] * U[k, :]
            U[i, k] = 0.0

    return L, U, P
