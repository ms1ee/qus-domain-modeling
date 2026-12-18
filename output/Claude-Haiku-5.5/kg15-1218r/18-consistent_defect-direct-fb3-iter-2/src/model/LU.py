"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute P A = L U with partial pivoting.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    L : ndarray, shape (m, k), unit lower triangular (k = min(m, n))
    U : ndarray, shape (k, n), upper triangular
    P : ndarray, shape (m, m), permutation matrix
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = U.shape
    k = min(m, n)

    L = np.zeros((m, k), dtype=float)
    perm = np.arange(m)

    for j in range(k):
        # Partial pivoting: choose the largest magnitude entry in column j.
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        L[j, j] = 1.0
        pivot = U[j, j]
        if pivot == 0.0:
            # Entire remaining column is zero; nothing to eliminate.
            continue
        for i in range(j + 1, m):
            factor = U[i, j] / pivot
            L[i, j] = factor
            U[i, :] -= factor * U[j, :]
            U[i, j] = 0.0

    P = np.eye(m)[perm]
    U_out = U[:k, :].copy()
    return L, U_out, P
