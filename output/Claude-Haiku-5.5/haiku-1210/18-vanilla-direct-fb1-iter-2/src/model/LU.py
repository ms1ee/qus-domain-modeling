"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation
    matrix, L is unit lower triangular (m x m) and U is upper trapezoidal (m x n).
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix")
    m, n = U.shape
    L = np.eye(m)
    perm = np.arange(m)

    for j in range(min(m, n)):
        # Choose the row with the largest absolute pivot candidate.
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        pivot = U[j, j]
        if pivot == 0.0:
            # Singular column: nothing to eliminate.
            continue

        for i in range(j + 1, m):
            factor = U[i, j] / pivot
            L[i, j] = factor
            U[i, j:] -= factor * U[j, j:]
            U[i, j] = 0.0

    P = np.eye(m)[perm]
    return L, U, P
