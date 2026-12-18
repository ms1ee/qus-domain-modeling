import numpy as np


def LU_factorization(A):
    """
    LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation matrix.
    For an m x n input, L is m x k, U is k x n, with k = min(m, n);
    L is unit lower triangular (in its top k x k block) and U is upper triangular.
    """
    W = np.array(A, dtype=float, copy=True)
    if W.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix")
    m, n = W.shape
    k = min(m, n)
    perm = np.arange(m)
    L = np.zeros((m, k))

    for j in range(k):
        p = j + int(np.argmax(np.abs(W[j:, j])))
        if p != j:
            W[[j, p], :] = W[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]
        pivot = W[j, j]
        if pivot != 0.0 and j + 1 < m:
            factors = W[j + 1:, j] / pivot
            L[j + 1:, j] = factors
            W[j + 1:, :] -= np.outer(factors, W[j, :])
            W[j + 1:, j] = 0.0

    L[np.arange(k), np.arange(k)] = 1.0
    U = np.triu(W[:k, :])
    P = np.eye(m)[perm]
    return L, U, P
