"""LU decomposition with partial pivoting."""
import numpy as np

_EPS = 1e-12


def LU_factorization(A):
    """Compute P @ A = L @ U.

    Returns:
        L: unit lower-triangular matrix (m x m)
        U: upper-triangular matrix (m x n)
        P: permutation matrix (m x m)
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("LU decomposition requires a 2-D matrix")
    m, n = A.shape
    U = A.copy()
    L = np.zeros((m, m), dtype=float)
    perm = np.arange(m)

    for k in range(min(m, n)):
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if abs(U[p, k]) < _EPS:
            # Column is (numerically) zero below the diagonal; nothing to eliminate.
            continue
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]
            perm[[k, p]] = perm[[p, k]]
        for i in range(k + 1, m):
            L[i, k] = U[i, k] / U[k, k]
            U[i, :] -= L[i, k] * U[k, :]
            U[i, k] = 0.0

    np.fill_diagonal(L, 1.0)
    P = np.eye(m)[perm]
    return L, U, P
