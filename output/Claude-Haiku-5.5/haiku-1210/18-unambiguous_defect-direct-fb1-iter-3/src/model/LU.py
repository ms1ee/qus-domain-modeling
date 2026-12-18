"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where
      - P is a permutation matrix,
      - L is unit lower triangular,
      - U is upper triangular.
    For an m x n input, L is m x k and U is k x n with k = min(m, n).
    """
    W = np.array(A, dtype=float, copy=True)
    if W.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = W.shape
    k = min(m, n)
    perm = np.arange(m)

    for j in range(k):
        p = j + int(np.argmax(np.abs(W[j:, j])))
        if p != j:
            W[[j, p], :] = W[[p, j], :]
            perm[[j, p]] = perm[[p, j]]
        pivot = W[j, j]
        if pivot == 0.0:
            continue
        W[j + 1:, j] /= pivot
        W[j + 1:, j + 1:] -= np.outer(W[j + 1:, j], W[j, j + 1:])

    L = np.tril(W[:, :k], -1) + np.eye(m, k)
    U = np.triu(W[:k, :])
    P = np.eye(m)[perm]
    return L, U, P
