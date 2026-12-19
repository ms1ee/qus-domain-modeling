"""LU decomposition with partial pivoting."""

import numpy as np

_EPS = 1e-12


def LU_factorization(A):
    """Compute P A = L U with partial pivoting.

    Returns (L, U, P) where L is unit lower triangular (m x m),
    U is upper trapezoidal (m x n) and P is a permutation matrix (m x m).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU decomposition requires a 2-D matrix")
    m, n = A.shape
    U = A
    L = np.eye(m)
    P = np.eye(m)

    for k in range(min(m, n)):
        # Pivot: pick the row with the largest absolute value in column k
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            if k > 0:
                L[[k, p], :k] = L[[p, k], :k]
        if abs(U[k, k]) < _EPS:
            continue
        for i in range(k + 1, m):
            L[i, k] = U[i, k] / U[k, k]
            U[i, k:] -= L[i, k] * U[k, k:]
            U[i, k] = 0.0

    return L, U, P
