"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of A with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation
    matrix. For an m x n matrix, L is m x r, U is r x n and P is m x m,
    with r = min(m, n). L is unit lower triangular and U is upper triangular.
    """
    W = np.array(A, dtype=float, copy=True)
    if W.ndim != 2:
        raise ValueError("LU_factorization expects a 2-D matrix")
    m, n = W.shape
    r = min(m, n)
    L = np.zeros((m, m), dtype=float)
    perm = np.arange(m)

    for k in range(r):
        p = k + int(np.argmax(np.abs(W[k:, k])))
        if p != k:
            W[[k, p], :] = W[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]
            perm[[k, p]] = perm[[p, k]]
        pivot = W[k, k]
        if pivot == 0.0:
            continue
        for i in range(k + 1, m):
            f = W[i, k] / pivot
            L[i, k] = f
            W[i, :] -= f * W[k, :]

    np.fill_diagonal(L, 1.0)
    U = np.triu(W)[:r, :]
    P = np.eye(m)[perm]
    return L[:, :r].copy(), U.copy(), P
