"""URV decomposition: A = U @ R @ V.T with U and V orthogonal and R lower-trapezoidal."""

import numpy as np

from .HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV decomposition of A.

    Returns (U, R, V) with A = U @ R @ V.T, where U (m x m) and V (n x n)
    are orthogonal and R (m x n) is lower trapezoidal. The first stage is a
    column-pivoted Householder QR (rank revealing); the second stage is a
    Householder QR applied to the transpose of the upper-triangular factor.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix.")
    m, n = A.shape

    W = A.copy()
    U1 = np.eye(m)
    perm = np.arange(n)

    for k in range(min(m, n)):
        # Column pivoting: bring the column with largest remaining norm to position k.
        norms = np.linalg.norm(W[k:, k:], axis=0)
        p = k + int(np.argmax(norms))
        if p != k:
            W[:, [k, p]] = W[:, [p, k]]
            perm[[k, p]] = perm[[p, k]]

        x = W[k:, k]
        nx = float(np.linalg.norm(x))
        if nx == 0.0:
            continue
        alpha = -np.copysign(nx, x[0])
        v = x.copy()
        v[0] -= alpha
        vv = float(v @ v)
        if vv == 0.0:
            continue
        W[k:, k:] -= 2.0 * np.outer(v, v @ W[k:, k:]) / vv
        W[k + 1:, k] = 0.0
        U1[:, k:] -= 2.0 * np.outer(U1[:, k:] @ v, v) / vv

    # W is now upper trapezoidal (m x n) and A @ Pm = U1 @ W.
    W = np.triu(W)
    Pm = np.eye(n)[:, perm]

    # W.T (n x m) = Q2 @ R2  ->  W = R2.T @ Q2.T
    Q2, R2 = householder_reflection(W.T)

    U = U1
    R = R2.T
    V = Pm @ Q2
    return U, R, V
