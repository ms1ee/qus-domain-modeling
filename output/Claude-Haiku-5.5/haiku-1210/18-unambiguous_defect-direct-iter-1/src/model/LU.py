"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute P @ A = L @ U with partial pivoting.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    (L, U, P) : L is (m, m) unit lower triangular, U is (m, n) upper
        trapezoidal, P is (m, m) permutation matrix, such that P @ A = L @ U.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU decomposition requires a 2-D matrix")

    m, n = A.shape
    U = A
    L = np.eye(m)
    P = np.eye(m)

    for k in range(min(m, n)):
        # Partial pivoting: choose the largest magnitude entry in column k.
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]

        if U[k, k] != 0.0:
            for i in range(k + 1, m):
                L[i, k] = U[i, k] / U[k, k]
                U[i, :] -= L[i, k] * U[k, :]
                U[i, k] = 0.0

    return L, np.triu(U), P
