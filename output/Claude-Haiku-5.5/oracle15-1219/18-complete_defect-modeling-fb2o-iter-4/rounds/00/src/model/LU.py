import numpy as np


def LU_factorization(A):
    """LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where L is unit lower
    triangular (m x m), U is upper trapezoidal (m x n) and P is a
    permutation matrix (m x m).
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix")
    m, n = U.shape

    P = np.eye(m)
    L = np.eye(m)

    for k in range(min(m, n)):
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if U[p, k] == 0.0:
            # Entire column below (and at) the diagonal is zero; nothing to eliminate.
            continue

        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]

        for i in range(k + 1, m):
            L[i, k] = U[i, k] / U[k, k]
            U[i, k:] -= L[i, k] * U[k, k:]
            U[i, k] = 0.0

    return L, U, P
