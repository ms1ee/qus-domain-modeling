"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute P @ A = L @ U.

    Parameters
    ----------
    A : array_like
        Square matrix.

    Returns
    -------
    (L, U, P) : tuple of numpy.ndarray
        L is unit lower triangular, U is upper triangular and P is the
        permutation matrix such that P @ A == L @ U.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2 or A.shape[0] != A.shape[1]:
        raise ValueError("LU decomposition requires a square 2-D matrix")

    n = A.shape[0]
    U = A.copy()
    L = np.eye(n)
    P = np.eye(n)

    for k in range(n):
        # Partial pivoting: choose the largest magnitude entry in column k.
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            # Swap already-computed multipliers of the two rows.
            L[[k, p], :k] = L[[p, k], :k]

        if U[k, k] == 0.0:
            # Singular column: no elimination needed below the pivot.
            continue

        for i in range(k + 1, n):
            L[i, k] = U[i, k] / U[k, k]
            U[i, :] -= L[i, k] * U[k, :]
            U[i, k] = 0.0

    return L, U, P
