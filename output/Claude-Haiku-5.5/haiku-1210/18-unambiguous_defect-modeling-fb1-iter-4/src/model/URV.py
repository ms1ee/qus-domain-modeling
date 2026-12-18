"""URV decomposition computed with column-pivoted Householder reduction.

The factorization satisfies A = U @ R @ V.T where U is m x m orthogonal,
R is m x n upper triangular (rank revealing through its diagonal) and
V is an n x n permutation matrix (orthogonal).
"""

import numpy as np

_EPS = 1e-15


def URV_factorization(A):
    """Return (U, R, V) such that A = U @ R @ V.T."""
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix")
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

        x = R[k:, k].copy()
        norm_x = np.linalg.norm(x)
        if norm_x < _EPS:
            continue
        alpha = -norm_x if x[0] >= 0 else norm_x
        v = x.copy()
        v[0] -= alpha
        vnorm = np.linalg.norm(v)
        if vnorm < _EPS:
            continue
        v /= vnorm
        R[k:, k:] -= 2.0 * np.outer(v, v @ R[k:, k:])
        U[:, k:] -= 2.0 * np.outer(U[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    R = np.triu(R)
    V = np.eye(n)[:, perm]
    return U, R, V
</content>
