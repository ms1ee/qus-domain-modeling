"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R upper triangular."""

import numpy as np

from .HouseHold import householder_reflection


def URV_factorization(A):
    """Return (U, R, V) with A = U @ R @ V.T.

    U is m x m orthogonal, V is n x n orthogonal, and R is m x n upper triangular
    (rows beyond min(m, n) are zero).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape

    # Step 1: A = U @ R1 with R1 upper trapezoidal (Householder QR).
    U, R1 = householder_reflection(A)
    R = R1.copy()
    V = np.eye(n)

    # Step 2: R1 = T @ V.T with T upper triangular, by reducing rows
    # from the bottom up using reflections acting on leading columns.
    K = min(m, n)
    for k in range(K - 1, -1, -1):
        r = R[k, :k + 1].copy()
        norm_r = float(np.linalg.norm(r))
        if norm_r == 0.0:
            continue
        sign = 1.0 if r[-1] >= 0 else -1.0
        alpha = -sign * norm_r
        v = r.copy()
        v[-1] -= alpha
        vv = float(v @ v)
        if vv == 0.0:
            continue

        # Right-multiply the leading k+1 columns by H = I - 2 v v^T / (v^T v).
        Rs = R[:, :k + 1]
        R[:, :k + 1] = Rs - np.outer(2.0 * (Rs @ v) / vv, v)
        Vs = V[:, :k + 1]
        V[:, :k + 1] = Vs - np.outer(2.0 * (Vs @ v) / vv, v)
        R[k, :k] = 0.0

    return U, R, V
