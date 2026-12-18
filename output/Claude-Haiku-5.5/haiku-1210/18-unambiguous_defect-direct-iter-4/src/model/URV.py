"""URV decomposition using Householder reduction with column pivoting.

Returns (U, R, V) with A = U @ R @ V.T, where U is orthogonal (m x m),
R is upper trapezoidal (m x n) with its trailing block small for rank-deficient
input (rank revealing), and V is orthogonal (n x n); here V is a permutation matrix.
"""

import numpy as np


def URV_factorization(A):
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    R = A.copy()
    U = np.eye(m)
    perm = np.arange(n)

    for j in range(k):
        # Column pivoting: bring the column with largest remaining norm to position j.
        norms = np.linalg.norm(R[j:, j:], axis=0)
        p = j + int(np.argmax(norms))
        if p != j:
            R[:, [j, p]] = R[:, [p, j]]
            perm[[j, p]] = perm[[p, j]]

        x = R[j:, j].copy()
        norm_x = float(np.linalg.norm(x))
        if norm_x == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        v = x.copy()
        v[0] += sign * norm_x
        vv = float(v @ v)
        if vv == 0.0:
            continue
        R[j:, :] -= np.outer(2.0 * v / vv, v @ R[j:, :])
        U[:, j:] -= np.outer((U[:, j:] @ v) * (2.0 / vv), v)

    R = np.triu(R)
    V = np.eye(n)[:, perm]
    return U, R, V
