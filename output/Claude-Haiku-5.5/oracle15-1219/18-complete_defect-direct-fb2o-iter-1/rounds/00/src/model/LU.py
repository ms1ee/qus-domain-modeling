"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Args:
        A: square numpy float array of shape (n, n).

    Returns:
        (L, U, P) where P is a permutation matrix, L is unit lower triangular,
        U is upper triangular and P @ A = L @ U.

    Raises:
        ValueError: if A is not a square 2-D array.
    """
    A = np.asarray(A, dtype=float)
    if A.ndim != 2 or A.shape[0] != A.shape[1]:
        raise ValueError(f"LU decomposition requires a square matrix, got shape {A.shape}")

    n = A.shape[0]
    U = A.copy()
    L = np.eye(n)
    P = np.eye(n)

    for k in range(n - 1):
        # Partial pivoting: choose the row with the largest absolute value in column k.
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            if k > 0:
                L[[k, p], :k] = L[[p, k], :k]

        if U[k, k] == 0.0:
            # Singular column: no elimination needed for this step.
            continue

        for i in range(k + 1, n):
            L[i, k] = U[i, k] / U[k, k]
            U[i, k:] -= L[i, k] * U[k, k:]
            U[i, k] = 0.0

    return L, np.triu(U), P
