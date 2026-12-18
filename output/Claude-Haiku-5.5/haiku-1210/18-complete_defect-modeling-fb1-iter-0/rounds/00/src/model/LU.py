"""LU decomposition with partial pivoting: P @ A = L @ U."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) where P is a permutation matrix, L is unit lower
    trapezoidal (m x k), U is upper trapezoidal (k x n), k = min(m, n),
    and P @ A = L @ U.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape
    k = min(m, n)
    perm = np.arange(m)
    L = np.zeros((m, k))

    for j in range(k):
        p = j + int(np.argmax(np.abs(A[j:, j])))
        if p != j:
            A[[j, p], :] = A[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]
        if A[j, j] != 0.0:
            L[j + 1:, j] = A[j + 1:, j] / A[j, j]
            A[j + 1:, j:] -= np.outer(L[j + 1:, j], A[j, j:])
        A[j + 1:, j] = 0.0

    L = L + np.eye(m, k)
    U = np.triu(A[:k, :])
    P = np.eye(m)[perm]
    return L, U, P
