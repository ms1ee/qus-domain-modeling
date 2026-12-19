"""URV decomposition using column-pivoted Householder reduction."""

import numpy as np


def URV_factorization(A):
    """Factor A (m x n) as A = U @ R @ V.T.

    U is m x m orthogonal, R is m x n upper trapezoidal (rank revealing
    through column pivoting), and V is n x n orthogonal (a permutation).

    Returns:
        (U, R, V)
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("URV decomposition requires a two-dimensional matrix")
    m, n = R.shape
    U = np.eye(m)
    perm = np.arange(n)

    for k in range(min(m, n)):
        # Column pivoting: move the column with largest remaining norm to k.
        col_norms = np.sum(R[k:, k:] ** 2, axis=0)
        j = k + int(np.argmax(col_norms))
        if j != k:
            R[:, [k, j]] = R[:, [j, k]]
            perm[[k, j]] = perm[[j, k]]

        x = R[k:, k]
        nx = np.linalg.norm(x)
        if nx == 0.0:
            continue
        alpha = -np.copysign(nx, x[0])
        v = x.copy()
        v[0] -= alpha
        vv = float(v @ v)
        if vv == 0.0:
            continue

        R[k:, k:] -= np.outer(2.0 * v / vv, v @ R[k:, k:])
        R[k + 1:, k] = 0.0
        U[:, k:] -= np.outer(U[:, k:] @ v, 2.0 * v / vv)

    # A @ P = U @ R, so A = U @ R @ P.T and V = P.
    V = np.eye(n)[:, perm]
    return U, R, V
