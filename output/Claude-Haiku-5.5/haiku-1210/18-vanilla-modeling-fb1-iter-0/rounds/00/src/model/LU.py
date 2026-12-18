"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    (L, U, P) : tuple of numpy.ndarray
        L is (m, m) unit lower triangular, U is (m, n) upper triangular,
        P is (m, m) permutation matrix, and P @ A = L @ U.
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix")
    m, n = U.shape
    P = np.eye(m)
    L = np.eye(m)
    tol = 1e-300

    for k in range(min(m, n)):
        # Partial pivoting: choose the largest magnitude entry in column k.
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]

        if abs(U[k, k]) <= tol:
            continue

        for i in range(k + 1, m):
            L[i, k] = U[i, k] / U[k, k]
            U[i, k:] -= L[i, k] * U[k, k:]
            U[i, k] = 0.0

    return L, U, P
