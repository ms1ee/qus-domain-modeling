"""LU decomposition with partial pivoting: P @ A = L @ U."""
import numpy as np

_PIVOT_TOL = 1e-12


def LU_factorization(A):
    """Return (L, U, P) with P @ A = L @ U.

    L is unit lower triangular (m x m), U is upper echelon (m x n),
    P is a permutation matrix (m x m). Works for rectangular matrices.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU decomposition requires a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    U = A
    L = np.eye(m)
    perm = np.arange(m)

    for j in range(k):
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        pivot = U[j, j]
        if abs(pivot) < _PIVOT_TOL:
            continue  # no elimination needed in this column

        for i in range(j + 1, m):
            factor = U[i, j] / pivot
            L[i, j] = factor
            U[i, j:] -= factor * U[j, j:]
            U[i, j] = 0.0

    P = np.eye(m)[perm]
    return L, U, P
