"""URV decomposition via Householder QR with column pivoting.

Returns orthogonal U (m x m), upper trapezoidal R (m x n) and orthogonal
V (n x n) such that A = U @ R @ V.T.  Column pivoting orders the columns
so that the rank-revealing structure of R is exposed.
"""

import numpy as np

_EPS = 1e-12


def _householder_vector(x):
    norm_x = np.linalg.norm(x)
    if norm_x < _EPS:
        return None
    sign = 1.0 if x[0] >= 0 else -1.0
    alpha = -sign * norm_x
    v = x.copy()
    v[0] -= alpha
    norm_v = np.linalg.norm(v)
    if norm_v < _EPS:
        return None
    return v / norm_v


def URV_factorization(A):
    """Return (U, R, V) with A = U @ R @ V.T."""
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix.")
    m, n = R.shape
    U = np.eye(m, dtype=float)
    perm = np.arange(n)

    for k in range(min(m, n)):
        # Column pivoting: move the column with largest remaining norm to k.
        col_norms = np.sum(R[k:, k:] ** 2, axis=0)
        p = k + int(np.argmax(col_norms))
        if p != k:
            R[:, [k, p]] = R[:, [p, k]]
            perm[[k, p]] = perm[[p, k]]

        if k == m - 1:
            continue
        v = _householder_vector(R[k:, k])
        if v is None:
            continue
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        U[:, k:] -= 2.0 * np.outer(U[:, k:] @ v, v)

    R = np.triu(R)
    V = np.eye(n, dtype=float)[:, perm]
    return U, R, V
