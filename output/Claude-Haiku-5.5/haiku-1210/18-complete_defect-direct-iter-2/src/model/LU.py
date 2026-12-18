"""LU decomposition with partial pivoting."""

import numpy as np

_TOL = 1e-12


def LU_factorization(A):
    """Compute P @ A = L @ U with partial pivoting.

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
    perm = np.arange(m)

    for k in range(min(m, n)):
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]
            perm[[k, p]] = perm[[p, k]]
        pivot = U[k, k]
        if abs(pivot) < _TOL:
            continue
        for i in range(k + 1, m):
            factor = U[i, k] / pivot
            L[i, k] = factor
            U[i, k:] -= factor * U[k, k:]
            U[i, k] = 0.0

    P = np.eye(m)[perm]
    return L, U, P
