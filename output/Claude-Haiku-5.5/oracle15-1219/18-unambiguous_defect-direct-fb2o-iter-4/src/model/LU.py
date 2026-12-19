import numpy as np


def LU_factorization(A):
    """
    LU decomposition with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation matrix,
    L is unit lower triangular and U is upper triangular.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2 or A.shape[0] != A.shape[1]:
        raise ValueError("LU decomposition requires a square matrix")

    n = A.shape[0]
    U = A.copy()
    L = np.zeros((n, n), dtype=float)
    P = np.eye(n, dtype=float)

    for k in range(n):
        # Partial pivoting: choose the row with the largest absolute pivot.
        pivot_row = k + int(np.argmax(np.abs(U[k:, k])))
        if pivot_row != k:
            U[[k, pivot_row], :] = U[[pivot_row, k], :]
            P[[k, pivot_row], :] = P[[pivot_row, k], :]
            L[[k, pivot_row], :k] = L[[pivot_row, k], :k]

        if U[k, k] != 0.0:
            for i in range(k + 1, n):
                factor = U[i, k] / U[k, k]
                L[i, k] = factor
                U[i, :] -= factor * U[k, :]
                U[i, k] = 0.0

    np.fill_diagonal(L, 1.0)
    return L, U, P
