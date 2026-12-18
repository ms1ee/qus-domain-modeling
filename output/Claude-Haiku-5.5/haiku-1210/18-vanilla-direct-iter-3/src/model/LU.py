"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation
    matrix, L is unit lower triangular and U is upper triangular.
    Raises ValueError for non-square input.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU decomposition requires a 2-D matrix.")
    n, m = A.shape
    if n != m:
        raise ValueError(
            f"LU decomposition requires a square matrix, got {n}x{m}."
        )

    P = np.eye(n)
    for k in range(n):
        # Partial pivoting: choose the largest magnitude entry in column k.
        pivot = k + int(np.argmax(np.abs(A[k:, k])))
        if pivot != k:
            A[[k, pivot], :] = A[[pivot, k], :]
            P[[k, pivot], :] = P[[pivot, k], :]
        if A[k, k] == 0.0:
            # Singular column: no elimination needed below the pivot.
            continue
        for i in range(k + 1, n):
            # Store multiplier in the strictly lower part of A.
            A[i, k] = A[i, k] / A[k, k]
            A[i, k + 1:] -= A[i, k] * A[k, k + 1:]

    L = np.tril(A, -1) + np.eye(n)
    U = np.triu(A)
    return L, U, P
