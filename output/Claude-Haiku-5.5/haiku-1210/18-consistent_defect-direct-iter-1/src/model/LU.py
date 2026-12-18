"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where
      L is an m x m unit lower-triangular matrix,
      U is an m x n upper-trapezoidal matrix,
      P is an m x m permutation matrix.
    """
    W = np.array(A, dtype=float, copy=True)
    if W.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix")
    m, n = W.shape
    perm = np.arange(m)
    L = np.eye(m, dtype=float)
    tol = 1e-12
    k_max = min(m, n)

    for k in range(k_max):
        # Partial pivoting: choose the row with the largest magnitude in column k
        p = k + int(np.argmax(np.abs(W[k:, k])))
        if p != k:
            W[[k, p], :] = W[[p, k], :]
            perm[[k, p]] = perm[[p, k]]
            L[[k, p], :k] = L[[p, k], :k]

        pivot = W[k, k]
        if abs(pivot) < tol:
            # Column is (numerically) zero below the diagonal; nothing to eliminate
            W[k + 1:, k] = 0.0
            continue

        for i in range(k + 1, m):
            factor = W[i, k] / pivot
            L[i, k] = factor
            W[i, k:] -= factor * W[k, k:]
            W[i, k] = 0.0

    U = np.triu(W)
    P = np.eye(m, dtype=float)[perm]
    return L, U, P
