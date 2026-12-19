import numpy as np


def LU_factorization(A):
    """LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation matrix,
    L is unit lower triangular and U is upper triangular.
    For an m x n matrix, L is m x k and U is k x n with k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix.")
    m, n = A.shape
    k = min(m, n)
    P = np.eye(m)
    L = np.zeros((m, k))

    for j in range(k):
        p = j + int(np.argmax(np.abs(A[j:, j])))
        if p != j:
            A[[j, p], :] = A[[p, j], :]
            P[[j, p], :] = P[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]

        pivot = A[j, j]
        if pivot != 0.0:
            for i in range(j + 1, m):
                L[i, j] = A[i, j] / pivot
                A[i, :] -= L[i, j] * A[j, :]
                A[i, j] = 0.0
        L[j, j] = 1.0

    U = np.triu(A[:k, :])
    return L, U, P
