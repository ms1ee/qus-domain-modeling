"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute P @ A = L @ U.

    Parameters
    ----------
    A : array_like, square matrix (n x n)

    Returns
    -------
    (L, U, P) : numpy float arrays
        L is unit lower triangular, U is upper triangular,
        P is a permutation matrix such that P @ A = L @ U.
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2 or U.shape[0] != U.shape[1]:
        raise ValueError("LU decomposition requires a square matrix")

    n = U.shape[0]
    L = np.eye(n)
    P = np.eye(n)

    for k in range(n):
        # Partial pivoting: choose the largest magnitude entry in column k.
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            # Swap the already computed multipliers of rows k and p.
            L[[k, p], :k] = L[[p, k], :k]

        pivot = U[k, k]
        if pivot != 0.0:
            for i in range(k + 1, n):
                L[i, k] = U[i, k] / pivot
                U[i, k:] -= L[i, k] * U[k, k:]
                U[i, k] = 0.0

    return L, U, P
