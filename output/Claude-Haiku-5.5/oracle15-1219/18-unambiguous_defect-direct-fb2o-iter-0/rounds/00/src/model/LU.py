"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where
      - L is m x r unit lower-trapezoidal (r = min(m, n)),
      - U is r x n upper-trapezoidal,
      - P is an m x m permutation matrix.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix")
    m, n = A.shape
    r = min(m, n)

    W = A.copy()
    L = np.zeros((m, r))
    perm = np.arange(m)
    tiny = np.finfo(float).eps

    for k in range(r):
        p = k + int(np.argmax(np.abs(W[k:, k])))
        if p != k:
            W[[k, p]] = W[[p, k]]
            L[[k, p], :k] = L[[p, k], :k]
            perm[[k, p]] = perm[[p, k]]

        pivot = W[k, k]
        if abs(pivot) > tiny:
            L[k + 1:, k] = W[k + 1:, k] / pivot
            W[k + 1:, k:] -= np.outer(L[k + 1:, k], W[k, k:])
        W[k + 1:, k] = 0.0
        L[k, k] = 1.0

    U = np.triu(W[:r, :])
    P = np.eye(m)[perm]
    return L, U, P
