"""LU decomposition with partial pivoting."""
import numpy as np


def LU_factorization(A):
    """Compute P @ A = L @ U using partial pivoting.

    Returns (L, U, P) where L is unit lower triangular, U is upper triangular
    and P is a permutation matrix.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("LU decomposition requires a 2-D matrix")
    n, m = A.shape
    if n != m:
        raise ValueError(f"LU decomposition requires a square matrix, got {n}x{m}")

    U = A.copy()
    L = np.eye(n)
    P = np.eye(n)

    for k in range(n - 1):
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            L[[k, p], :k] = L[[p, k], :k]
        if U[k, k] == 0.0:
            continue
        for i in range(k + 1, n):
            L[i, k] = U[i, k] / U[k, k]
            U[i, k:] -= L[i, k] * U[k, k:]
            U[i, k] = 0.0

    return L, U, P
