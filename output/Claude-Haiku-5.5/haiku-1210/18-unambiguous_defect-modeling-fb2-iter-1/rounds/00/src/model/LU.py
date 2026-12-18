"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute LU decomposition with partial pivoting.

    Args:
        A: square matrix (array-like, convertible to float ndarray).

    Returns:
        (L, U, P) where P @ A = L @ U, L is unit lower triangular,
        U is upper triangular and P is a permutation matrix.

    Raises:
        ValueError: if A is not a 2-D square matrix.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2 or A.shape[0] != A.shape[1]:
        raise ValueError("LU decomposition requires a square 2-D matrix, "
                         f"got shape {A.shape}.")

    n = A.shape[0]
    U = A
    L = np.zeros((n, n), dtype=float)
    P = np.eye(n, dtype=float)

    for k in range(n):
        # Partial pivoting: choose the largest magnitude entry in column k.
        pivot = k + int(np.argmax(np.abs(U[k:, k])))
        if pivot != k:
            U[[k, pivot], :] = U[[pivot, k], :]
            P[[k, pivot], :] = P[[pivot, k], :]
            L[[k, pivot], :k] = L[[pivot, k], :k]

        if U[k, k] == 0.0:
            # Singular column: nothing to eliminate below the pivot.
            continue

        for i in range(k + 1, n):
            L[i, k] = U[i, k] / U[k, k]
            U[i, k:] -= L[i, k] * U[k, k:]
            U[i, k] = 0.0

    L = L + np.eye(n, dtype=float)
    U = np.triu(U)
    return L, U, P
