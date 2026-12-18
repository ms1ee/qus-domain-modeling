"""URV decomposition computed with column-pivoted Householder reduction."""

import numpy as np


def URV_factorization(A):
    """Compute a URV decomposition A = U @ R @ V.T.

    U is m x m orthogonal, R is m x n upper triangular, and V is n x n
    orthogonal (a permutation matrix produced by column pivoting).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")
    m, n = R.shape
    U = np.eye(m)
    perm = np.arange(n)

    for k in range(min(m, n)):
        # Column pivoting: bring the column with the largest remaining norm to position k.
        norms = np.linalg.norm(R[k:, k:], axis=0)
        p = k + int(np.argmax(norms))
        if p != k:
            R[:, [k, p]] = R[:, [p, k]]
            perm[[k, p]] = perm[[p, k]]

        x = R[k:, k].copy()
        nx = float(np.linalg.norm(x))
        if nx == 0.0:
            continue
        alpha = -np.copysign(nx, x[0])
        v = x.copy()
        v[0] -= alpha
        nv = float(np.linalg.norm(v))
        if nv == 0.0:
            continue
        v /= nv

        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        U[:, k:] -= 2.0 * np.outer(U[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    # A[:, perm] = U @ R, and V = P with P = eye(n)[:, perm], so A = U @ R @ V.T.
    V = np.eye(n)[:, perm]
    return U, R, V
