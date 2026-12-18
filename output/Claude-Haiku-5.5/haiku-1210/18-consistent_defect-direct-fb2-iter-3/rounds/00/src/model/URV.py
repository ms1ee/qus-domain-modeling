"""URV decomposition computed with column-pivoted Householder QR.

A = U @ R @ V.T where U is orthogonal, R is upper triangular and
V is a permutation matrix (hence orthogonal).
"""

import numpy as np


def _as_float_matrix(A):
    arr = np.array(A, dtype=float)
    if arr.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    return arr


def URV_factorization(A):
    """Compute A = U @ R @ V.T.

    Returns:
        U: (m, m) orthogonal matrix
        R: (m, n) upper-triangular matrix
        V: (n, n) orthogonal (permutation) matrix
    """
    R = _as_float_matrix(A).copy()
    m, n = R.shape
    U = np.eye(m)
    perm = np.arange(n)

    for k in range(min(m, n)):
        # Column pivoting: bring the column with largest remaining norm to position k
        norms = np.sum(R[k:, k:] ** 2, axis=0)
        p = k + int(np.argmax(norms))
        if p != k:
            R[:, [k, p]] = R[:, [p, k]]
            perm[[k, p]] = perm[[p, k]]

        # Householder reflection to zero below-diagonal entries of column k
        if m - k > 1:
            x = R[k:, k].copy()
            nx = np.linalg.norm(x)
            if nx == 0.0:
                continue
            alpha = -np.copysign(nx, x[0])
            v = x.copy()
            v[0] -= alpha
            vn = np.linalg.norm(v)
            if vn == 0.0:
                continue
            v /= vn
            R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
            U[:, k:] -= 2.0 * np.outer(U[:, k:] @ v, v)

    R = np.triu(R)
    V = np.eye(n)[:, perm]
    return U, R, V
