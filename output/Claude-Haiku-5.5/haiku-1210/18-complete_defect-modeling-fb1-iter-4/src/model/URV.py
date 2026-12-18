"""URV decomposition: A = U @ R @ V.T.

U and V are orthogonal, R has the rank-revealing lower-triangular form
    R = [[T, 0], [0, 0]]  with T lower triangular of size rank x rank.
"""
import numpy as np

from .HouseHold import householder_reflection


def _householder_pivot_qr(A):
    """QR with column pivoting: A[:, perm] = Q @ R (via Householder)."""
    m, n = A.shape
    R = A.copy()
    Q = np.eye(m)
    perm = np.arange(n)

    for k in range(min(m, n)):
        norms = np.sum(R[k:, k:] ** 2, axis=0)
        p = k + int(np.argmax(norms))
        if p != k:
            R[:, [k, p]] = R[:, [p, k]]
            perm[[k, p]] = perm[[p, k]]
        x = R[k:, k].copy()
        nx = float(np.linalg.norm(x))
        if nx == 0.0:
            continue
        alpha = -nx if x[0] >= 0 else nx
        v = x.copy()
        v[0] -= alpha
        vn = float(np.linalg.norm(v))
        if vn == 0.0:
            continue
        v /= vn
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0
        R[k, k] = alpha

    return Q, np.triu(R), perm


def URV_factorization(A):
    """Compute A = U @ R @ V.T.

    Returns (U, R, V):
      U: m x m orthogonal
      R: m x n, with the leading rank x rank block lower triangular and
         all other entries zero
      V: n x n orthogonal
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")
    m, n = A.shape

    Q, R1, perm = _householder_pivot_qr(A)

    k = min(m, n)
    d = np.abs(np.diag(R1)[:k]) if k > 0 else np.zeros(0)
    if k > 0:
        tol = max(m, n) * np.finfo(float).eps * float(d[0])
        r = int(np.sum(d > tol))
    else:
        r = 0

    P = np.eye(n)[:, perm]

    R = np.zeros((m, n))
    if r == 0:
        Wq = np.eye(n)
    else:
        M = R1[:r, :]
        Wq, Rf = householder_reflection(M.T)  # M.T = Wq @ Rf
        R[:r, :r] = Rf[:r, :r].T

    U = Q
    V = P @ Wq
    return U, R, V
