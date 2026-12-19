"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Factor a square matrix A as P @ A = L @ U.

    Returns:
        (L, U, P): L is unit lower triangular, U is upper triangular,
        and P is the permutation matrix.
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2 or U.shape[0] != U.shape[1]:
        raise ValueError("LU decomposition requires a square matrix")

    n = U.shape[0]
    P = np.eye(n)
    L = np.eye(n)

    for k in range(n):
        # Partial pivoting: choose the largest absolute value in column k.
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]

        if U[k, k] == 0:
            # Singular column: nothing to eliminate below the pivot.
            continue

        for i in range(k + 1, n):
            L[i, k] = U[i, k] / U[k, k]
            U[i, :] -= L[i, k] * U[k, :]

    U = np.triu(U)
    return L, U, P
