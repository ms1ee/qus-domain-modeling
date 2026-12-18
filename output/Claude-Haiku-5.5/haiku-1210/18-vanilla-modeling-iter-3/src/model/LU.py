"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of A with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where:
      - P is an n x n permutation matrix,
      - L is an n x k unit lower-trapezoidal matrix,
      - U is a k x m upper-trapezoidal matrix,
    with k = min(n, m). For square matrices these are the usual square factors.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU_factorization expects a two-dimensional matrix.")
    n, m = A.shape
    k = min(n, m)

    work = A.copy()
    perm = np.arange(n)
    L = np.zeros((n, k), dtype=float)

    for j in range(k):
        # Partial pivoting: choose the largest magnitude entry in column j.
        p = j + int(np.argmax(np.abs(work[j:, j])))
        if p != j:
            work[[j, p], :] = work[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        L[j, j] = 1.0
        pivot = work[j, j]
        if pivot == 0.0:
            # Column is (numerically) zero below the diagonal; nothing to eliminate.
            continue

        for i in range(j + 1, n):
            factor = work[i, j] / pivot
            L[i, j] = factor
            work[i, j:] -= factor * work[j, j:]
            work[i, j] = 0.0

    U = np.triu(work[:k, :])
    P = np.eye(n)[perm]
    return L, U, P
