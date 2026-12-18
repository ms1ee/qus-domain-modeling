"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of A with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation
    matrix, L is unit lower triangular and U is upper triangular (trapezoidal
    when A is not square).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix")
    m, n = A.shape
    eps = 1e-12

    P = np.eye(m)
    L = np.eye(m)

    for k in range(min(m, n)):
        # Partial pivoting: choose the largest magnitude entry in column k.
        pivot = k + int(np.argmax(np.abs(A[k:, k])))
        if pivot != k:
            A[[k, pivot], :] = A[[pivot, k], :]
            P[[k, pivot], :] = P[[pivot, k], :]
            L[[k, pivot], :k] = L[[pivot, k], :k]

        if abs(A[k, k]) < eps:
            # No pivot available in this column; leave multipliers at zero.
            continue

        for i in range(k + 1, m):
            L[i, k] = A[i, k] / A[k, k]
            A[i, k:] -= L[i, k] * A[k, k:]
            A[i, k] = 0.0

    U = np.triu(A)
    return L, U, P
