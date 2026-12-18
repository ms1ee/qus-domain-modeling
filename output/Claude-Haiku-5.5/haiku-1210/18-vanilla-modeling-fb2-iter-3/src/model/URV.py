"""URV decomposition: A = U @ R @ V.T.

Implemented with Householder QR using column pivoting (rank-revealing).
U is orthogonal, R is upper-trapezoidal, and V is a permutation matrix
(orthogonal). Small trailing diagonal entries of R reveal the numerical rank.
"""

import numpy as np

_EPS = 1e-12


def URV_factorization(A):
    """Compute A = U @ R @ V.T.

    Returns:
        U: m x m orthogonal matrix.
        R: m x n upper-trapezoidal matrix.
        V: n x n orthogonal (permutation) matrix.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")
    m, n = R.shape
    U = np.eye(m)
    perm = np.arange(n)

    for k in range(min(m, n)):
        # Column pivoting: bring the column with largest remaining norm to position k.
        norms = np.sum(R[k:, k:] ** 2, axis=0)
        p = k + int(np.argmax(norms))
        if p != k:
            R[:, [k, p]] = R[:, [p, k]]
            perm[[k, p]] = perm[[p, k]]

        x = R[k:, k].copy()
        s = 1.0 if x[0] >= 0 else -1.0
        alpha = -s * np.linalg.norm(x)
        v = x.copy()
        v[0] -= alpha
        vnorm = np.linalg.norm(v)
        if vnorm < _EPS:
            R[k + 1:, k] = 0.0
            continue
        v /= vnorm
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        U[:, k:] -= 2.0 * np.outer(U[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    R = np.triu(R)
    V = np.eye(n)[:, perm]
    return U, R, V
