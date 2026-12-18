"""URV decomposition using Householder QR with column pivoting.

The factorisation returned satisfies A = U @ R @ V.T where
U is orthogonal, R is upper trapezoidal (rank-revealing ordering of
columns) and V is a permutation matrix.
"""

import numpy as np

_EPS = 1e-12


def URV_factorization(A):
    """Compute A = U @ R @ V.T.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    U : ndarray, shape (m, m)  orthogonal
    R : ndarray, shape (m, n)  upper trapezoidal
    V : ndarray, shape (n, n)  orthogonal (permutation matrix)
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix")
    m, n = R.shape
    U = np.eye(m)
    perm = np.arange(n)

    for k in range(min(m, n)):
        # Column pivoting: bring the column with the largest remaining norm forward.
        col_norms = np.sum(R[k:, k:] ** 2, axis=0)
        p = k + int(np.argmax(col_norms))
        if p != k:
            R[:, [k, p]] = R[:, [p, k]]
            perm[[k, p]] = perm[[p, k]]

        x = R[k:, k]
        sigma = np.linalg.norm(x)
        if sigma <= _EPS:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * sigma
        v = x.copy()
        v[0] -= alpha
        nv = np.linalg.norm(v)
        if nv <= _EPS:
            continue
        v /= nv

        R[k:, k:] -= 2.0 * np.outer(v, v @ R[k:, k:])
        U[:, k:] -= 2.0 * np.outer(U[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    V = np.eye(n)[:, perm]
    return U, np.triu(R), V
