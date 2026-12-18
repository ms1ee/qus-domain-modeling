"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute P @ A = L @ U.

    Returns (L, U, P) where P is a permutation matrix, L is unit lower
    trapezoidal (m x k) and U is upper trapezoidal (k x n), k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU_factorization requires a 2-D matrix")
    m, n = A.shape
    r = min(m, n)
    perm = np.arange(m)

    for k in range(r):
        p = k + int(np.argmax(np.abs(A[k:, k])))
        if A[p, k] == 0.0:
            # Entire column below (and at) the diagonal is zero; nothing to eliminate.
            continue
        if p != k:
            A[[k, p], :] = A[[p, k], :]
            perm[[k, p]] = perm[[p, k]]
        A[k + 1:, k] /= A[k, k]
        if k + 1 < n:
            A[k + 1:, k + 1:] -= np.outer(A[k + 1:, k], A[k, k + 1:])

    L = np.tril(A[:, :r], -1) + np.eye(m, r)
    U = np.triu(A[:r, :])
    P = np.eye(m)[perm]
    return L, U, P
