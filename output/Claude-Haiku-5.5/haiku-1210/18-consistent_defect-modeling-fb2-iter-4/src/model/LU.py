"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where:
      - P is a permutation matrix (m x m),
      - L is unit lower trapezoidal (m x k),
      - U is upper trapezoidal (k x n),
    with k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix")
    m, n = A.shape
    k = min(m, n)
    W = A.copy()
    perm = np.arange(m)
    L = np.zeros((m, k))

    for j in range(k):
        p = j + int(np.argmax(np.abs(W[j:, j])))
        if p != j:
            W[[j, p], :] = W[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]
        L[j, j] = 1.0
        pivot = W[j, j]
        if pivot == 0.0:
            continue
        for i in range(j + 1, m):
            f = W[i, j] / pivot
            L[i, j] = f
            W[i, j:] -= f * W[j, j:]

    U = np.triu(W[:k, :])
    P = np.eye(m)[perm]
    return L, U, P
