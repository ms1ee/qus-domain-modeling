"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R upper triangular.

The decomposition is computed with Householder QR using column pivoting, so
columns are ordered to make the diagonal of R (approximately) non-increasing in
magnitude, which exposes the numerical rank. The column permutation is returned
as the orthogonal matrix V.
"""

import numpy as np


def URV_factorization(A):
    """Compute A = U @ R @ V.T.

    Returns (U, R, V) where U (m x m) and V (n x n) are orthogonal,
    and R (m x n) is upper triangular (upper trapezoidal if m != n).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix")
    m, n = R.shape
    U = np.eye(m)
    perm = np.arange(n)

    for k in range(min(m, n)):
        # Column pivoting: bring the column with the largest remaining norm to position k.
        col_norms = np.sum(R[k:, k:] ** 2, axis=0)
        j = k + int(np.argmax(col_norms))
        if j != k:
            R[:, [k, j]] = R[:, [j, k]]
            perm[[k, j]] = perm[[j, k]]

        x = R[k:, k]
        normx = float(np.linalg.norm(x))
        if normx == 0.0:
            continue
        alpha = -np.copysign(normx, x[0])
        v = x.copy()
        v[0] -= alpha
        nv = float(np.linalg.norm(v))
        if nv == 0.0:
            continue
        v /= nv

        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        U[:, k:] -= 2.0 * np.outer(U[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    # A @ P = U @ R, where P = eye(n)[:, perm] is the column permutation.
    V = np.eye(n)[:, perm]
    return U, R, V
