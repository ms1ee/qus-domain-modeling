"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute P @ A = L @ U.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    L : ndarray, shape (m, m)  unit lower triangular
    U : ndarray, shape (m, n)  upper trapezoidal
    P : ndarray, shape (m, m)  permutation matrix
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix")
    m, n = U.shape
    L = np.zeros((m, m), dtype=float)
    perm = np.arange(m)
    tiny = 1e-14

    for k in range(min(m, n)):
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if abs(U[p, k]) < tiny:
            # No usable pivot in this column; zero out residual noise.
            U[k:, k] = 0.0
            continue
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]
            perm[[k, p]] = perm[[p, k]]
        for i in range(k + 1, m):
            L[i, k] = U[i, k] / U[k, k]
            U[i, :] -= L[i, k] * U[k, :]
            U[i, k] = 0.0

    np.fill_diagonal(L, 1.0)
    P = np.eye(m)[perm]
    return L, U, P
