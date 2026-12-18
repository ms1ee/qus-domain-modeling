"""URV decomposition using column-pivoted Householder reduction.

A = U @ R @ V.T where U is orthogonal, V is orthogonal (a permutation),
and R is upper triangular with its trailing (rank-deficient) rows zeroed.
"""

import numpy as np


def URV_factorization(A):
    """Return (U, R, V) such that A = U @ R @ V.T."""
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix")
    m, n = R.shape
    if m == 0 or n == 0:
        raise ValueError("URV_factorization requires a non-empty matrix")

    U = np.eye(m)
    perm = np.arange(n)
    k_max = min(m, n)

    for k in range(k_max):
        # Column pivoting: bring the column with the largest remaining norm forward.
        norms = np.linalg.norm(R[k:, k:], axis=0)
        p = k + int(np.argmax(norms))
        if p != k:
            R[:, [k, p]] = R[:, [p, k]]
            perm[[k, p]] = perm[[p, k]]

        x = R[k:, k].copy()
        normx = float(np.linalg.norm(x))
        if normx == 0.0:
            continue
        alpha = -np.copysign(normx, x[0])
        v = x
        v[0] -= alpha
        nv = float(np.linalg.norm(v))
        if nv == 0.0:
            continue
        v /= nv
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        U[:, k:] -= 2.0 * np.outer(U[:, k:] @ v, v)

    R = np.triu(R)

    # Numerical rank determination from the (non-increasing) pivoted diagonal.
    diag = np.abs(np.diag(R))[:k_max]
    scale = float(np.max(np.abs(A))) if np.size(A) else 0.0
    tol = max(m, n) * np.finfo(float).eps * scale
    rank = 0
    while rank < k_max and diag[rank] > tol:
        rank += 1
    R[rank:, :] = 0.0

    # A @ P = U @ R, with P = eye(n)[:, perm]  =>  A = U @ R @ P.T
    V = np.eye(n)[:, perm]
    return U, R, V
