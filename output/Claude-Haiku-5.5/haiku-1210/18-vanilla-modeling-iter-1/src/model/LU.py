"""LU decomposition with partial pivoting."""

import numpy as np

_EPS = 1e-12


def LU_factorization(A):
    """Compute the LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where:
      - P is a permutation matrix (m x m),
      - L is unit lower-trapezoidal (m x k),
      - U is upper-trapezoidal (k x n),
    with k = min(m, n). For square matrices L is unit lower triangular
    and U is upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU_factorization expects a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    perm = np.arange(m)
    L = np.zeros((m, k))

    for j in range(k):
        # Partial pivoting: choose the largest magnitude entry in column j.
        p = j + int(np.argmax(np.abs(A[j:, j])))
        if p != j:
            A[[j, p], :] = A[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        L[j, j] = 1.0
        pivot = A[j, j]
        if abs(pivot) > _EPS:
            L[j + 1:, j] = A[j + 1:, j] / pivot
            A[j + 1:, j:] -= np.outer(L[j + 1:, j], A[j, j:])
        A[j + 1:, j] = 0.0

    U = np.triu(A[:k, :])
    P = np.eye(m)[perm]
    return L, U, P
