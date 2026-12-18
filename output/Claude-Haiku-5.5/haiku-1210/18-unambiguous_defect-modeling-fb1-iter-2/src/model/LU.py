import numpy as np


def LU_factorization(A):
    """
    LU decomposition with partial pivoting.
    Returns (L, U, P) such that P @ A = L @ U.
    L is unit lower triangular (m x k), U is upper trapezoidal (k x n),
    P is an m x m permutation matrix, k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape
    k = min(m, n)
    perm = np.arange(m)

    for j in range(k):
        p = j + int(np.argmax(np.abs(A[j:, j])))
        if p != j:
            A[[j, p], :] = A[[p, j], :]
            perm[[j, p]] = perm[[p, j]]
        pivot = A[j, j]
        if pivot != 0.0:
            A[j + 1:, j] /= pivot
            A[j + 1:, j + 1:] -= np.outer(A[j + 1:, j], A[j, j + 1:])

    L = np.tril(A[:, :k], -1) + np.eye(m, k)
    U = np.triu(A[:k, :])
    P = np.eye(m)[perm]
    return L, U, P
