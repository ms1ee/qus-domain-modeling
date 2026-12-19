"""URV decomposition via Householder QR with column pivoting."""

import numpy as np


def URV_factorization(A):
    """Compute a URV factorization of A.

    Returns (U, R, V) with A = U @ R @ V.T, where U (m x m) and V (n x n)
    are orthogonal (V is a permutation matrix), and R (m x n) is upper
    trapezoidal. Column pivoting places the most significant columns first,
    making R suitable for rank revealing.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = R.shape
    U = np.eye(m, dtype=float)
    perm = np.arange(n)
    eps = 1e-14

    for j in range(min(m, n)):
        norms = np.sum(R[j:, j:] ** 2, axis=0)
        c = j + int(np.argmax(norms))
        if c != j:
            R[:, [j, c]] = R[:, [c, j]]
            perm[[j, c]] = perm[[c, j]]

        x = R[j:, j].copy()
        s = 1.0 if x[0] >= 0 else -1.0
        alpha = -s * float(np.linalg.norm(x))
        v = x.copy()
        v[0] -= alpha
        nv = float(np.linalg.norm(v))
        if nv < eps:
            R[j + 1:, j] = 0.0
            continue
        v /= nv
        R[j:, :] -= 2.0 * np.outer(v, v @ R[j:, :])
        U[:, j:] -= 2.0 * np.outer(U[:, j:] @ v, v)
        R[j + 1:, j] = 0.0

    R = np.triu(R)
    V = np.eye(n, dtype=float)[:, perm]
    return U, R, V
