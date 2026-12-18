"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute P A = L U with partial pivoting.

    Returns (L, U, P) where P is the permutation matrix.
    For an m x n input with k = min(m, n): L is m x k (unit lower
    trapezoidal) and U is k x n (upper trapezoidal).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU decomposition requires a 2-D matrix")
    m, n = A.shape
    k = min(m, n)
    L = np.zeros((m, k))
    perm = np.arange(m)

    for j in range(k):
        pivot = j + int(np.argmax(np.abs(A[j:, j])))
        if pivot != j:
            A[[j, pivot], :] = A[[pivot, j], :]
            L[[j, pivot], :j] = L[[pivot, j], :j]
            perm[[j, pivot]] = perm[[pivot, j]]
        L[j, j] = 1.0
        if A[j, j] != 0.0:
            for i in range(j + 1, m):
                factor = A[i, j] / A[j, j]
                L[i, j] = factor
                A[i, j:] -= factor * A[j, j:]
        else:
            # Column is zero below the diagonal; nothing to eliminate.
            pass

    U = np.triu(A[:k, :])
    P = np.eye(m)[perm]
    return L, U, P
