"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation matrix.
    For an m x n matrix, L is m x k and U is k x n with k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU_factorization expects a 2-D matrix")
    m, n = A.shape
    k = min(m, n)
    L = np.zeros((m, k))
    for i in range(k):
        L[i, i] = 1.0
    perm = np.arange(m)

    for j in range(k):
        # Partial pivoting: choose the largest magnitude entry in column j
        p = j + int(np.argmax(np.abs(A[j:, j])))
        if p != j:
            A[[j, p], :] = A[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        pivot = A[j, j]
        if pivot != 0.0:
            factors = A[j + 1:, j] / pivot
            L[j + 1:, j] = factors
            A[j + 1:, j:] -= np.outer(factors, A[j, j:])

    U = np.triu(A[:k, :])
    P = np.eye(m)[perm]
    return L, U, P
</content>
