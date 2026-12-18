"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation
    matrix. For an m x n input, L has shape (m, k), U has shape (k, n),
    and P has shape (m, m), with k = min(m, n). For square matrices L is
    unit lower triangular and U is upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix.")
    m, n = A.shape
    k = min(m, n)
    P = np.eye(m)
    L = np.zeros((m, k))
    U = np.zeros((k, n))

    for j in range(k):
        # Partial pivoting: choose the largest magnitude entry in column j.
        p = j + int(np.argmax(np.abs(A[j:, j])))
        if p != j:
            A[[j, p], :] = A[[p, j], :]
            P[[j, p], :] = P[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]

        pivot = A[j, j]
        L[j, j] = 1.0
        if pivot != 0.0:
            L[j + 1:, j] = A[j + 1:, j] / pivot
            A[j + 1:, j:] -= np.outer(L[j + 1:, j], A[j, j:])
        else:
            L[j + 1:, j] = 0.0

        U[j, j:] = A[j, j:]

    return L, U, P
