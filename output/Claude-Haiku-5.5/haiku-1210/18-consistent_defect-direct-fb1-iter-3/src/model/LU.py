import numpy as np


def LU_factorization(A):
    """LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation matrix.
    For an m x n input with k = min(m, n):
        L is m x k (unit lower trapezoidal), U is k x n (upper trapezoidal).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix.")
    m, n = A.shape
    k = min(m, n)

    W = A.copy()
    perm = np.arange(m)
    L = np.zeros((m, k), dtype=float)

    for j in range(k):
        p = j + int(np.argmax(np.abs(W[j:, j])))
        if p != j:
            W[[j, p], :] = W[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        L[j, j] = 1.0
        pivot = W[j, j]
        if pivot == 0.0:
            # Column is zero below the diagonal; nothing to eliminate.
            continue
        for i in range(j + 1, m):
            L[i, j] = W[i, j] / pivot
            W[i, j:] -= L[i, j] * W[j, j:]
            W[i, j] = 0.0

    U = np.triu(W[:k, :])
    P = np.eye(m)[perm]
    return L, U, P
