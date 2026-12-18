"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute P @ A = L @ U.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    L : ndarray, shape (m, m)   unit lower triangular
    U : ndarray, shape (m, n)   upper trapezoidal
    P : ndarray, shape (m, m)   permutation matrix
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2:
        raise ValueError("LU_factorization expects a 2-D matrix")
    m, n = U.shape
    L = np.eye(m)
    P = np.eye(m)

    for k in range(min(m, n)):
        pivot = k + int(np.argmax(np.abs(U[k:, k])))
        if pivot != k:
            U[[k, pivot], :] = U[[pivot, k], :]
            P[[k, pivot], :] = P[[pivot, k], :]
            if k > 0:
                L[[k, pivot], :k] = L[[pivot, k], :k]
        if U[k, k] != 0.0:
            for i in range(k + 1, m):
                L[i, k] = U[i, k] / U[k, k]
                U[i, :] -= L[i, k] * U[k, :]
                U[i, k] = 0.0

    return L, np.triu(U), P
