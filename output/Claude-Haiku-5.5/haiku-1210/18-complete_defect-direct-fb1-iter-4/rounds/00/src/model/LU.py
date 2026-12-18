import numpy as np


def LU_factorization(A):
    """LU decomposition with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation matrix,
    L is unit lower triangular and U is upper triangular (echelon form for
    non-square matrices).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape
    k_max = min(m, n)

    P = np.eye(m)
    L = np.zeros((m, m))

    for k in range(k_max):
        p = k + int(np.argmax(np.abs(A[k:, k])))
        if p != k:
            A[[k, p], :] = A[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]

        if A[k, k] == 0.0:
            continue

        for i in range(k + 1, m):
            factor = A[i, k] / A[k, k]
            L[i, k] = factor
            A[i, k:] -= factor * A[k, k:]
            A[i, k] = 0.0

    np.fill_diagonal(L, 1.0)
    U = np.triu(A)
    return L, U, P
