"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute P @ A = L @ U.

    Parameters
    ----------
    A : array_like, square matrix

    Returns
    -------
    (L, U, P) : numpy float arrays
        L is unit lower triangular, U is upper triangular and P is a
        permutation matrix.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2 or A.shape[0] != A.shape[1]:
        raise ValueError("LU decomposition requires a square matrix")

    n = A.shape[0]
    L = np.zeros((n, n))
    perm = np.arange(n)

    for k in range(n):
        # Partial pivoting: choose the largest absolute value in column k.
        p = k + int(np.argmax(np.abs(A[k:, k])))
        if p != k:
            A[[k, p], :] = A[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]
            perm[[k, p]] = perm[[p, k]]

        L[k, k] = 1.0
        pivot = A[k, k]
        if pivot == 0.0:
            # Singular column: no elimination needed below the pivot.
            continue
        for i in range(k + 1, n):
            L[i, k] = A[i, k] / pivot
            A[i, k:] -= L[i, k] * A[k, k:]

    U = np.triu(A)
    P = np.eye(n)[perm]
    return L, U, P
