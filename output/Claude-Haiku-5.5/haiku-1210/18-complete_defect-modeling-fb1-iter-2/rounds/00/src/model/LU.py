"""LU decomposition with partial pivoting."""

import numpy as np


def LU_factorization(A):
    """Compute the LU factorization of A with partial pivoting.

    For an m x n matrix A with k = min(m, n):
        L: m x k unit lower trapezoidal matrix
        U: k x n upper trapezoidal matrix
        P: m x m permutation matrix
    such that P @ A = L @ U.

    Returns:
        (L, U, P)
    """
    W = np.array(A, dtype=float, copy=True)
    if W.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    if not np.all(np.isfinite(W)):
        raise ValueError("matrix contains non-finite values")

    m, n = W.shape
    k = min(m, n)
    perm = np.arange(m)
    Lm = np.zeros((m, m))

    for j in range(k):
        # Partial pivoting: choose the largest magnitude entry in column j.
        p = j + int(np.argmax(np.abs(W[j:, j])))
        if p != j:
            W[[j, p], :] = W[[p, j], :]
            Lm[[j, p], :j] = Lm[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]

        pivot = W[j, j]
        if pivot == 0.0:
            # Entire remaining column is zero; no elimination needed.
            continue
        for i in range(j + 1, m):
            multiplier = W[i, j] / pivot
            Lm[i, j] = multiplier
            W[i, j] = 0.0
            W[i, j + 1:] -= multiplier * W[j, j + 1:]

    L = Lm[:, :k].copy()
    for j in range(k):
        L[j, j] = 1.0
    U = W[:k, :].copy()
    P = np.eye(m)[perm]
    return L, U, P
