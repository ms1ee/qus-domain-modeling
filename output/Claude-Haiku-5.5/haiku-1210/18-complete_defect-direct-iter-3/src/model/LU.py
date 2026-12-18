"""LU decomposition with partial pivoting."""
import numpy as np


def LU_factorization(A):
    """Compute P A = L U with partial pivoting.

    Returns (L, U, P) where L is unit lower triangular (m x m),
    U is upper triangular (m x n) and P is a permutation matrix (m x m).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    m, n = A.shape
    U = A
    L = np.eye(m, dtype=float)
    perm = np.arange(m)

    for k in range(min(m, n)):
        # Choose pivot row with largest absolute value in column k
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]
            perm[[k, p]] = perm[[p, k]]
        pivot = U[k, k]
        if pivot == 0.0:
            continue
        for i in range(k + 1, m):
            L[i, k] = U[i, k] / pivot
            U[i, k:] -= L[i, k] * U[k, k:]
            U[i, k] = 0.0

    P = np.eye(m, dtype=float)[perm]
    return L, np.triu(U), P
