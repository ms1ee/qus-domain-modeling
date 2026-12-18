"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute P A = L U for a square matrix A.

    Returns:
        (L, U, P): L unit lower triangular, U upper triangular,
        P permutation matrix such that P @ A == L @ U.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2 or A.shape[0] != A.shape[1]:
        raise ValueError("LU decomposition requires a square 2-D matrix")
    n = A.shape[0]

    U = A
    L = np.eye(n)
    P = np.eye(n)
    scale = max(1.0, float(np.max(np.abs(A)))) if n > 0 else 1.0
    tol = 1e-12 * scale

    for k in range(n):
        p = k + int(np.argmax(np.abs(U[k:, k])))
        if p != k:
            U[[k, p], :] = U[[p, k], :]
            P[[k, p], :] = P[[p, k], :]
            if k > 0:
                L[[k, p], :k] = L[[p, k], :k]

        pivot = U[k, k]
        if abs(pivot) <= tol:
            # Singular column: no elimination needed below the pivot.
            U[k + 1:, k] = 0.0
            continue

        L[k + 1:, k] = U[k + 1:, k] / pivot
        U[k + 1:, k:] -= np.outer(L[k + 1:, k], U[k, k:])
        U[k + 1:, k] = 0.0

    U = np.triu(U)
    return L, U, P
