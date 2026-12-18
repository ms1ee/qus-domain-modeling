"""LU decomposition with partial pivoting."""
import numpy as np


def LU_factorization(A):
    """Compute P @ A = L @ U using Gaussian elimination with partial pivoting.

    Returns (L, U, P) where L is unit lower triangular, U is upper triangular
    and P is the permutation matrix. For a square matrix L and U are square.
    """
    W = np.array(A, dtype=float, copy=True)
    if W.ndim != 2:
        raise ValueError("LU factorization requires a two-dimensional matrix")
    m, n = W.shape
    k = min(m, n)
    L = np.zeros((m, k))
    perm = np.arange(m)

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
            factor = W[i, j] / pivot
            L[i, j] = factor
            W[i, j:] -= factor * W[j, j:]

    U = np.triu(W[:k, :])
    P = np.eye(m)[perm]
    return L, U, P
