"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation matrix,
    L is unit lower triangular (m x k) and U is upper trapezoidal (k x n),
    with k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape
    k = min(m, n)

    U = A.copy()
    L = np.zeros((m, m), dtype=float)
    perm = np.arange(m)

    for j in range(k):
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]
        pivot = U[j, j]
        if pivot != 0.0:
            for i in range(j + 1, m):
                L[i, j] = U[i, j] / pivot
                U[i, :] -= L[i, j] * U[j, :]
                U[i, j] = 0.0

    for i in range(m):
        L[i, i] = 1.0

    P = np.eye(m, dtype=float)[perm]
    L_out = L[:, :k]
    U_out = np.triu(U[:k, :])
    return L_out, U_out, P
