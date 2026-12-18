"""LU decomposition with partial pivoting."""
import numpy as np


def LU_factorization(A):
    """Compute PA = LU with partial pivoting.

    Returns (L, U, P) where P is the permutation matrix such that P @ A = L @ U.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2 or A.shape[0] != A.shape[1]:
        raise ValueError("LU decomposition requires a square matrix.")
    n = A.shape[0]
    U = A
    L = np.zeros((n, n), dtype=float)
    perm = np.arange(n)

    for k in range(n):
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            if k > 0:
                L[[k, p], :k] = L[[p, k], :k]
            perm[[k, p]] = perm[[p, k]]
        L[k, k] = 1.0
        if U[k, k] == 0.0:
            continue
        for i in range(k + 1, n):
            L[i, k] = U[i, k] / U[k, k]
            U[i, k:] -= L[i, k] * U[k, k:]
            U[i, k] = 0.0

    U = np.triu(U)
    P = np.eye(n)[perm]
    return L, U, P
