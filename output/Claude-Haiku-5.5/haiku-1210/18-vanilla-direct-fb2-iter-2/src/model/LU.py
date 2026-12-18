"""LU decomposition with partial pivoting."""

import numpy as np

_EPS = 1e-12


def LU_factorization(A):
    """Compute P A = L U with partial pivoting.

    Parameters
    ----------
    A : array_like, square matrix

    Returns
    -------
    (L, U, P) : numpy float arrays
        L unit lower triangular, U upper triangular, P permutation matrix.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2 or A.shape[0] != A.shape[1]:
        raise ValueError("LU decomposition requires a square matrix")

    n = A.shape[0]
    U = A.copy()
    L = np.eye(n)
    P = np.eye(n)

    for k in range(n - 1):
        # Partial pivoting: choose largest magnitude in column k at/below row k.
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]

        if abs(U[k, k]) < _EPS:
            # Column is (numerically) zero below the diagonal; nothing to eliminate.
            continue

        for i in range(k + 1, n):
            L[i, k] = U[i, k] / U[k, k]
            U[i, k:] = U[i, k:] - L[i, k] * U[k, k:]
            U[i, k] = 0.0

    return L, U, P
