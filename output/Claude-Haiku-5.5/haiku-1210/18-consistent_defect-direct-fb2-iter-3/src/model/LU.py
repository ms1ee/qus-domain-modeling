"""LU decomposition with partial pivoting."""

import numpy as np


def _as_float_matrix(A):
    arr = np.array(A, dtype=float)
    if arr.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    return arr


def LU_factorization(A):
    """Compute P @ A = L @ U using Gaussian elimination with partial pivoting.

    Returns:
        L: (m, k) unit lower-triangular factor, k = min(m, n)
        U: (k, n) upper-triangular factor
        P: (m, m) permutation matrix
    """
    A = _as_float_matrix(A).copy()
    m, n = A.shape
    k = min(m, n)
    perm = np.arange(m)
    L = np.zeros((m, k))

    for j in range(k):
        p = j + int(np.argmax(np.abs(A[j:, j])))
        if p != j:
            A[[j, p], :] = A[[p, j], :]
            perm[[j, p]] = perm[[p, j]]
            L[[j, p], :j] = L[[p, j], :j]
        L[j, j] = 1.0
        pivot = A[j, j]
        if pivot != 0.0:
            L[j + 1:, j] = A[j + 1:, j] / pivot
            A[j + 1:, j:] -= np.outer(L[j + 1:, j], A[j, j:])

    U = np.triu(A[:k, :])
    P = np.eye(m)[perm]
    return L, U, P
