"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute P @ A = L @ U using Gaussian elimination with partial pivoting.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    (L, U, P) : tuple of numpy.ndarray
        L has shape (m, k) (unit lower trapezoidal),
        U has shape (k, n) (upper trapezoidal),
        P has shape (m, m) (permutation matrix),
        where k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix.")
    m, n = A.shape
    k = min(m, n)
    eps = np.finfo(float).eps * max(m, n, 1) * max(1.0, float(np.max(np.abs(A))) if A.size else 1.0)

    work = A.copy()
    L = np.zeros((m, k), dtype=float)
    perm = list(range(m))

    for j in range(k):
        # Partial pivoting: choose the largest magnitude entry in column j.
        p = j + int(np.argmax(np.abs(work[j:, j])))
        if p != j:
            work[[j, p], :] = work[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[j], perm[p] = perm[p], perm[j]

        pivot = work[j, j]
        if abs(pivot) > eps:
            for i in range(j + 1, m):
                factor = work[i, j] / pivot
                L[i, j] = factor
                work[i, j:] -= factor * work[j, j:]
                work[i, j] = 0.0
        L[j, j] = 1.0

    U = np.triu(work[:k, :])
    P = np.eye(m, dtype=float)[perm]
    return L, U, P
