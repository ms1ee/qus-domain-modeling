"""LU decomposition with partial pivoting."""
import numpy as np

_EPS = 1e-12


def LU_factorization(A):
    """Compute P @ A = L @ U with partial pivoting.

    Returns (L, U, P) where L is unit lower triangular (m x k),
    U is upper triangular (k x n), P is an m x m permutation matrix,
    and k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU_factorization expects a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    W = A.copy()
    L = np.zeros((m, k))
    perm = np.arange(m)

    for j in range(k):
        p = j + int(np.argmax(np.abs(W[j:, j])))
        if p != j:
            W[[j, p], :] = W[[p, j], :]
            L[[j, p], :] = L[[p, j], :]
            perm[[j, p]] = perm[[p, j]]
        L[j, j] = 1.0
        pivot = W[j, j]
        if abs(pivot) > _EPS:
            L[j + 1:, j] = W[j + 1:, j] / pivot
            W[j + 1:, j:] -= np.outer(L[j + 1:, j], W[j, j:])
        W[j + 1:, j] = 0.0

    U = np.triu(W[:k, :])
    P = np.eye(m)[perm]
    return L, U, P
