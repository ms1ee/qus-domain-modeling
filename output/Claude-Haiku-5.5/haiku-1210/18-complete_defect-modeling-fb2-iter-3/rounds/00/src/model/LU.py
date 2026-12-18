import numpy as np


def LU_factorization(A):
    """
    LU decomposition with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation matrix,
    L is unit lower triangular (m x k) and U is upper triangular (k x n),
    with k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU decomposition requires a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    work = A.copy()
    perm = np.arange(m)
    L = np.zeros((m, k))

    for j in range(k):
        p = j + int(np.argmax(np.abs(work[j:, j])))
        if p != j:
            work[[j, p], :] = work[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]
        pivot = work[j, j]
        if pivot != 0.0:
            L[j + 1:, j] = work[j + 1:, j] / pivot
            work[j + 1:, j:] -= np.outer(L[j + 1:, j], work[j, j:])
        L[j, j] = 1.0

    U = np.triu(work[:k, :])
    P = np.eye(m)[perm]
    return L, U, P
