"""LU decomposition with partial pivoting."""

import numpy as np

_EPS = 1e-14


def LU_factorization(A):
    """Compute P A = L U using Gaussian elimination with partial pivoting.

    Returns:
        (L, U, P): L is unit lower triangular (m x m), U is upper
        trapezoidal (m x n), P is a permutation matrix (m x m).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Input must be a 2-D matrix.")
    m, n = A.shape
    k = min(m, n)

    U = A.copy()
    L = np.eye(m)
    P = np.eye(m)

    for j in range(k):
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            P[[j, p], :] = P[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]

        if abs(U[j, j]) > _EPS:
            for i in range(j + 1, m):
                L[i, j] = U[i, j] / U[j, j]
                U[i, :] -= L[i, j] * U[j, :]
                U[i, j] = 0.0

    U = np.triu(U)
    return L, U, P
