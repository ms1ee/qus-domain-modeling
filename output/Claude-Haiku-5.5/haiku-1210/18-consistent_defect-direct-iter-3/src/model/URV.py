"""URV decomposition via Householder QR with column pivoting."""

import numpy as np

from model.HouseHold import _householder_vector


def URV_factorization(A):
    """Return (U, R, V) with A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal, R (m x n) is upper triangular
    (rank-revealing ordering of the columns through pivoting).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")
    m, n = R.shape
    U = np.eye(m)
    perm = np.arange(n)

    for k in range(min(m, n)):
        # Column pivoting: bring the column with largest remaining norm to position k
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
        R[k + 1:, k] = 0.0

    # A @ P = U @ R, with P = I[:, perm], so A = U @ R @ P.T
    V = np.eye(n)[:, perm]
    return U, np.triu(R), V
