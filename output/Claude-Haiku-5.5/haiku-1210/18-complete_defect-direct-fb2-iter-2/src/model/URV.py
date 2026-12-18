"""URV decomposition computed with column-pivoted Householder reduction.

The factorization satisfies A = U @ R @ V.T where U (m x m) and V (n x n)
are orthogonal, R (m x n) is upper triangular, and V is a permutation matrix
chosen so that the largest remaining column norms are pivoted first, which
reveals the numerical rank along the diagonal of R.
"""

import numpy as np


def URV_factorization(A):
    """Return (U, R, V) such that A = U @ R @ V.T."""
    A = np.asarray(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")
    m, n = A.shape

    R = A.copy()
    U = np.eye(m)
    perm = np.arange(n)

    for k in range(min(m, n)):
        # Column pivoting: bring the column with largest remaining norm to k.
        norms = np.linalg.norm(R[k:, k:], axis=0)
        p = k + int(np.argmax(norms))
        if p != k:
            R[:, [k, p]] = R[:, [p, k]]
            perm[[k, p]] = perm[[p, k]]

        if k >= m - 1:
            continue

        x = R[k:, k]
        normx = float(np.linalg.norm(x))
        if normx == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        v = x.copy()
        v[0] += sign * normx
        nv = float(np.linalg.norm(v))
        if nv == 0.0:
            continue
        v /= nv

        R[k:, k:] -= 2.0 * np.outer(v, v @ R[k:, k:])
        R[k + 1:, k] = 0.0
        U[:, k:] -= 2.0 * np.outer(U[:, k:] @ v, v)

    # Permutation matrix V with A @ V = U @ R.
    V = np.eye(n)[:, perm]
    return U, R, V
