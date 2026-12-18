"""URV decomposition: A = U @ R @ V.T with orthogonal U and V and
upper triangular R whose last rows are zero (rank-revealing)."""

import numpy as np


def _pivoted_householder_qr(A):
    """Column-pivoted Householder QR: A[:, perm] = Q @ R."""
    R = np.array(A, dtype=float, copy=True)
    m, n = R.shape
    Q = np.eye(m)
    perm = np.arange(n)

    for k in range(min(m, n)):
        col_norms = np.sum(R[k:, k:] ** 2, axis=0)
        p = k + int(np.argmax(col_norms))
        if p != k:
            R[:, [k, p]] = R[:, [p, k]]
            perm[[k, p]] = perm[[p, k]]

        x = R[k:, k].copy()
        normx = np.linalg.norm(x)
        if normx == 0.0:
            continue
        alpha = -np.copysign(normx, x[0])
        v = x
        v[0] -= alpha
        vn = np.linalg.norm(v)
        if vn == 0.0:
            continue
        v = v / vn
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    return Q, np.triu(R), perm


def URV_factorization(A):
    """Return (U, R, V) with A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal; R (m x n) is upper triangular
    with its trailing m - r rows zero, where r is the numerical rank.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("A must be a 2-D matrix")
    m, n = A.shape

    # Step 1: A P = Q1 R1 (column-pivoted QR).
    Q1, R1, perm = _pivoted_householder_qr(A)
    P = np.eye(n)[:, perm]

    scale = float(np.max(np.abs(R1))) if R1.size else 0.0
    if scale == 0.0:
        return Q1, np.zeros((m, n)), P

    # Numerical rank from the pivoted diagonal.
    tol = max(m, n) * np.finfo(float).eps * scale
    diag = np.abs(np.diag(R1))
    r = 0
    while r < min(m, n) and diag[r] > tol:
        r += 1
    if r == 0:
        return Q1, np.zeros((m, n)), P

    # Step 2: RQ-type reduction of the top r rows: Rtop = T @ W.T.
    Rtop = R1[:r, :]
    Xf = Rtop[::-1, ::-1]
    Q2, R2 = np.linalg.qr(Xf.T, mode="complete")  # Q2: n x n, R2: n x r
    T = R2.T[::-1, ::-1]                          # r x n, upper triangular pattern
    W = Q2[::-1, ::-1]                            # n x n orthogonal

    R_final = np.zeros((m, n))
    R_final[:r, :] = T

    U = Q1
    V = P @ W
    return U, np.triu(R_final), V
