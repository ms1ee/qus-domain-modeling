"""URV decomposition: A = U @ R @ V.T with rank-revealing column pivoting."""

import numpy as np


def _householder_qr_full(M):
    """Full Householder QR of M: M = Q @ R with Q orthogonal."""
    M = np.array(M, dtype=float)
    m, n = M.shape
    R = M.copy()
    Q = np.eye(m)
    for k in range(min(m, n)):
        x = R[k:, k]
        norm_x = np.linalg.norm(x)
        if norm_x == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x.copy()
        v[0] -= alpha
        vv = v @ v
        if vv == 0.0:
            continue
        R[k:, :] -= np.outer(2.0 * v / vv, v @ R[k:, :])
        Q[:, k:] -= np.outer(Q[:, k:] @ v, 2.0 * v / vv)
        R[k + 1:, k] = 0.0
    return Q, np.triu(R)


def URV_factorization(A):
    """Compute the URV decomposition A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal; R (m x n) is upper triangular
    in its leading block, with the rank of A concentrated in the top-left
    part (column pivoting is used in the first stage).
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")
    m, n = A.shape

    # Stage 1: column-pivoted Householder QR, A @ P = Q1 @ R1
    W = A.copy()
    Q1 = np.eye(m)
    perm = np.arange(n)
    for k in range(min(m, n)):
        sub_norms = np.linalg.norm(W[k:, k:], axis=0)
        p = k + int(np.argmax(sub_norms))
        if p != k:
            W[:, [k, p]] = W[:, [p, k]]
            perm[[k, p]] = perm[[p, k]]
        x = W[k:, k]
        norm_x = np.linalg.norm(x)
        if norm_x == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x.copy()
        v[0] -= alpha
        vv = v @ v
        if vv == 0.0:
            continue
        W[k:, :] -= np.outer(2.0 * v / vv, v @ W[k:, :])
        Q1[:, k:] -= np.outer(Q1[:, k:] @ v, 2.0 * v / vv)
        W[k + 1:, k] = 0.0
    R1 = np.triu(W)
    P = np.eye(n)[:, perm]

    # Stage 2: QR of R1.T, R1.T = Q2 @ R2, so R1 = R2.T @ Q2.T
    Q2, R2 = _householder_qr_full(R1.T)

    U = Q1
    R = R2.T
    V = P @ Q2
    return U, R, V
