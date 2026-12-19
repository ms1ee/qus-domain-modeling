"""LU decomposition with partial pivoting (supports rectangular matrices)."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where
      - L is m x k unit lower-trapezoidal (k = min(m, n)),
      - U is k x n upper-trapezoidal,
      - P is an m x m permutation matrix.
    """
    W = np.array(A, dtype=float, copy=True)
    if W.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix.")
    m, n = W.shape
    k = min(m, n)
    L = np.zeros((m, k))
    U = np.zeros((k, n))
    perm = np.arange(m)

    for j in range(k):
        p = j + int(np.argmax(np.abs(W[j:, j])))
        if p != j:
            W[[j, p], :] = W[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]
        L[j, j] = 1.0
        pivot = W[j, j]
        if pivot != 0.0:
            L[j + 1:, j] = W[j + 1:, j] / pivot
            W[j + 1:, j + 1:] -= np.outer(L[j + 1:, j], W[j, j + 1:])
        U[j, j:] = W[j, j:]

    P = np.eye(m)[perm]
    return L, U, P
