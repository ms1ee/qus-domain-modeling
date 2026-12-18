"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting of a square matrix.

    Returns (L, U, P) such that P @ A = L @ U, where
      L is unit lower triangular,
      U is upper triangular,
      P is a permutation matrix.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix.")
    n, m = A.shape
    if n != m:
        raise ValueError(f"LU factorization requires a square matrix, got {n}x{m}.")
    if n == 0:
        raise ValueError("LU factorization requires a non-empty matrix.")

    P = np.eye(n)
    L = np.zeros((n, n))

    for k in range(n):
        # Partial pivoting: choose the largest magnitude entry in column k.
        p = k + int(np.argmax(np.abs(A[k:, k])))
        if p != k:
            A[[k, p], :] = A[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            if k > 0:
                L[[k, p], :k] = L[[p, k], :k]

        pivot = A[k, k]
        if pivot == 0.0:
            # Singular column: nothing to eliminate.
            continue

        L[k + 1:, k] = A[k + 1:, k] / pivot
        A[k + 1:, k:] -= np.outer(L[k + 1:, k], A[k, k:])

    np.fill_diagonal(L, 1.0)
    U = np.triu(A)
    return L, U, P
