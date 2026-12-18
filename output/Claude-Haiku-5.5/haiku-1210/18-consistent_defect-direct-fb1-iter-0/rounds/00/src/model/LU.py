"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute P A = L U with partial pivoting.

    Args:
        A: square numpy float array.

    Returns:
        (L, U, P): L unit lower triangular, U upper triangular,
        P a permutation matrix such that P @ A = L @ U.

    Raises:
        ValueError: if A is not a square 2-D array.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2 or A.shape[0] != A.shape[1]:
        raise ValueError("LU decomposition requires a square matrix")
    n = A.shape[0]

    P = np.eye(n)
    L = np.zeros((n, n))
    U = A.copy()

    for k in range(n):
        pivot_row = k + int(np.argmax(np.abs(U[k:, k])))
        if pivot_row != k:
            U[[k, pivot_row], :] = U[[pivot_row, k], :]
            P[[k, pivot_row], :] = P[[pivot_row, k], :]
            L[[k, pivot_row], :k] = L[[pivot_row, k], :k]

        L[k, k] = 1.0
        pivot = U[k, k]
        if pivot == 0.0:
            # Singular column: no elimination needed below this pivot.
            continue
        for i in range(k + 1, n):
            factor = U[i, k] / pivot
            L[i, k] = factor
            U[i, k:] -= factor * U[k, k:]
            U[i, k] = 0.0

    return L, U, P
