"""LU decomposition with partial pivoting."""
import numpy as np


def LU_factorization(A):
    """Compute P @ A = L @ U for a square matrix A.

    Returns (L, U, P) where L is unit lower triangular, U is upper triangular
    and P is a permutation matrix.
    """
    M = np.array(A, dtype=float)
    if M.ndim != 2:
        raise ValueError("matrix must be 2-D")
    if M.shape[0] != M.shape[1]:
        raise ValueError("LU decomposition requires a square matrix")
    if M.size == 0:
        raise ValueError("matrix must be non-empty")

    n = M.shape[0]
    U = M.copy()
    L = np.eye(n)
    P = np.eye(n)

    for k in range(n):
        pivot = k + int(np.argmax(np.abs(U[k:, k])))
        if pivot != k:
            U[[k, pivot], :] = U[[pivot, k], :]
            P[[k, pivot], :] = P[[pivot, k], :]
            if k > 0:
                L[[k, pivot], :k] = L[[pivot, k], :k]
        if U[k, k] == 0.0:
            continue
        for i in range(k + 1, n):
            factor = U[i, k] / U[k, k]
            L[i, k] = factor
            U[i, :] -= factor * U[k, :]
        # Clean up entries that are zero by construction.
        U[k + 1:, k] = 0.0

    return L, np.triu(U), P
