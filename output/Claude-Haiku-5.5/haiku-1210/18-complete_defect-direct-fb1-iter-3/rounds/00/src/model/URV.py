"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R upper triangular."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute the URV decomposition A = U @ R @ V.T.

    The first stage is a Householder QR factorization A = U1 @ R1 (R1 upper
    trapezoidal). The second stage applies Householder reflections from the
    right to R1, row by row from the bottom up, to make the result upper
    triangular while accumulating the right orthogonal factor V.

    Returns:
        (U, R, V): U is m x m orthogonal, R is m x n upper triangular,
        V is n x n orthogonal, with A == U @ R @ V.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")
    m, n = A.shape

    U, R1 = householder_reflection(A)
    R = np.array(R1, dtype=float, copy=True)
    V = np.eye(n)

    for k in range(min(m, n) - 1, -1, -1):
        x = R[k, :k + 1].copy()
        norm_x = float(np.linalg.norm(x))
        if norm_x == 0.0:
            continue
        s = 1.0 if x[-1] >= 0 else -1.0
        alpha = -s * norm_x  # target: x H = alpha * e_last
        v = x.copy()
        v[-1] -= alpha
        vv = float(v @ v)
        if vv == 0.0:
            continue
        H = np.eye(k + 1) - 2.0 * np.outer(v, v) / vv
        R[:, :k + 1] = R[:, :k + 1] @ H
        V[:, :k + 1] = V[:, :k + 1] @ H
        R[k, :k] = 0.0

    R = np.triu(R)
    return U, R, V
