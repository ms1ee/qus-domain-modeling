"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation
    matrix. For an m x n input, L is m x k and U is k x n with k = min(m, n).
    L is unit lower triangular (in its leading k x k block) and U is upper
    triangular.
    """
    W = np.array(A, dtype=float, copy=True)
    if W.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix")
    m, n = W.shape
    k = min(m, n)

    perm = np.arange(m)
    L = np.zeros((m, k))

    for j in range(k):
        # Partial pivoting: choose the row with the largest magnitude entry.
        p = j + int(np.argmax(np.abs(W[j:, j])))
        if p != j:
            W[[j, p], :] = W[[p, j], :]
            perm[[j, p]] = perm[[p, j]]
            L[[j, p], :j] = L[[p, j], :j]

        if W[j, j] != 0.0:
            for i in range(j + 1, m):
                L[i, j] = W[i, j] / W[j, j]
                W[i, j:] -= L[i, j] * W[j, j:]
        L[j, j] = 1.0

    U = np.triu(W[:k, :])

    P = np.zeros((m, m))
    P[np.arange(m), perm] = 1.0

    return L, U, P
