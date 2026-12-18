"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute P A = L U with partial pivoting.

    Parameters
    ----------
    A : array_like, square matrix (n x n)

    Returns
    -------
    (L, U, P) : numpy float arrays
        L is unit lower triangular, U is upper triangular,
        P is the permutation matrix such that P @ A = L @ U.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2 or A.shape[0] != A.shape[1]:
        raise ValueError("LU decomposition requires a square matrix")

    n = A.shape[0]
    P = np.eye(n)
    L = np.eye(n)
    U = A
    eps = 1e-12

    for k in range(n):
        # Partial pivoting: choose the largest absolute value in column k.
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            if k > 0:
                L[[k, p], :k] = L[[p, k], :k]

        if abs(U[k, k]) < eps:
            # Singular (or numerically singular) pivot column: leave L column zero.
            continue

        for i in range(k + 1, n):
            L[i, k] = U[i, k] / U[k, k]
            U[i, k:] = U[i, k:] - L[i, k] * U[k, k:]
            U[i, k] = 0.0

    return L, np.triu(U), P
