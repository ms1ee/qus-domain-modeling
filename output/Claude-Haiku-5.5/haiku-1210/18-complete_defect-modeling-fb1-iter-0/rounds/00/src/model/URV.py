"""URV decomposition: A = U @ R @ V.T.

U is orthogonal, R is upper trapezoidal (rank-revealing: its trailing
rows vanish for a rank-deficient matrix), and V is an orthogonal
permutation matrix produced by Householder QR with column pivoting.
"""

import numpy as np


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    Returns (U, R, V) where U is (m, m) orthogonal, R is (m, n) upper
    trapezoidal, and V is (n, n) orthogonal.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = R.shape
    U = np.eye(m)
    perm = np.arange(n)
    k = min(m, n)

    for j in range(k):
        # Column pivoting: move the column with largest remaining norm to position j.
        norms = np.linalg.norm(R[j:, j:], axis=0)
        p = j + int(np.argmax(norms))
        if p != j:
            R[:, [j, p]] = R[:, [p, j]]
            perm[[j, p]] = perm[[p, j]]

        x = R[j:, j].copy()
        norm_x = np.linalg.norm(x)
        if norm_x == 0.0:
            continue
        alpha = -np.copysign(norm_x, x[0])
        v = x.copy()
        v[0] -= alpha
        v_norm_sq = v @ v
        if v_norm_sq == 0.0:
            continue
        R[j:, j:] -= np.outer(v, (2.0 / v_norm_sq) * (v @ R[j:, j:]))
        U[:, j:] -= np.outer((U[:, j:] @ v) * (2.0 / v_norm_sq), v)
        R[j + 1:, j] = 0.0
        R[j, j] = alpha

    R[np.abs(R) < 1e-15] = 0.0
    # A[:, perm] = U @ R  =>  A = U @ R @ P.T with P[:, k] = e_{perm[k]}
    V = np.eye(n)[:, perm]
    return U, R, V
