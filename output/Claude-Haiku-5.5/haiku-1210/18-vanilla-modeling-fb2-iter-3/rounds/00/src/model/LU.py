"""LU decomposition with partial pivoting (supports rectangular matrices)."""

import numpy as np

_EPS = 1e-12


def LU_factorization(A):
    """Compute P @ A = L @ U.

    Returns:
        L: m x k lower-triangular matrix with unit diagonal (k = min(m, n)).
        U: k x n upper-triangular matrix.
        P: m x m permutation matrix.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU decomposition requires a 2-D matrix")
    m, n = A.shape
    k = min(m, n)
    P = np.eye(m)
    L = np.zeros((m, k))
    U = A

    for j in range(k):
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            P[[j, p], :] = P[[p, j], :]

        L[j, j] = 1.0
        if abs(U[j, j]) < _EPS:
            # Singular column: no elimination needed below the pivot.
            L[j + 1:, j] = 0.0
            U[j + 1:, j] = 0.0
            continue

        L[j + 1:, j] = U[j + 1:, j] / U[j, j]
        U[j + 1:, :] -= np.outer(L[j + 1:, j], U[j, :])
        U[j + 1:, j] = 0.0

    return L, U[:k, :].copy(), P
