"""LU decomposition with partial pivoting.

Given an m x n matrix A, computes L (m x k), U (k x n) and a permutation
matrix P (m x m) with k = min(m, n) such that P @ A = L @ U.
"""

import numpy as np

_EPS = 1e-12


def LU_factorization(A):
    """Return (L, U, P) such that P @ A = L @ U.

    L is unit lower trapezoidal (m x k), U is upper trapezoidal (k x n),
    P is an m x m permutation matrix.
    """
    W = np.array(A, dtype=float, copy=True)
    if W.ndim != 2:
        raise ValueError("LU_factorization expects a 2-D matrix.")
    m, n = W.shape
    k = min(m, n)
    perm = np.arange(m)
    L = np.zeros((m, k), dtype=float)

    for j in range(k):
        # Partial pivoting: choose the largest absolute value in column j.
        p = j + int(np.argmax(np.abs(W[j:, j])))
        if p != j:
            W[[j, p], :] = W[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        pivot = W[j, j]
        if abs(pivot) < _EPS:
            # Singular column: no elimination needed for this step.
            continue

        L[j + 1:, j] = W[j + 1:, j] / pivot
        W[j + 1:, j:] -= np.outer(L[j + 1:, j], W[j, j:])

    for j in range(k):
        L[j, j] = 1.0

    U = np.triu(W[:k, :])
    P = np.eye(m, dtype=float)[perm]
    return L, U, P
