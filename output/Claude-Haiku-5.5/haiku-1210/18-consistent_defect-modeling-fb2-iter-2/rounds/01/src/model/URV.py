"""URV decomposition with column pivoting."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal. R (m x n) has its leading r x r
    block as a (lower) triangular matrix, where r is the numerical rank of A,
    and all other entries are zero.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix")
    m, n = A.shape
    kmax = min(m, n)

    R0 = A.copy()
    Q = np.eye(m, dtype=float)
    perm = np.arange(n)

    # Householder QR with column pivoting: A[:, perm] = Q @ R0
    for k in range(kmax):
        col_norms = np.sum(R0[k:, k:] ** 2, axis=0)
        j = k + int(np.argmax(col_norms))
        if j != k:
            R0[:, [k, j]] = R0[:, [j, k]]
            perm[[k, j]] = perm[[j, k]]
        x = R0[k:, k]
        norm_x = np.linalg.norm(x)
        if norm_x == 0.0:
            continue
        alpha = -norm_x if x[0] >= 0 else norm_x
        v = x.copy()
        v[0] -= alpha
        norm_v = np.linalg.norm(v)
        if norm_v == 0.0:
            continue
        v /= norm_v
        R0[k:, k:] -= 2.0 * np.outer(v, v @ R0[k:, k:])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    R0 = np.triu(R0)

    diag = np.abs(np.diag(R0)) if kmax > 0 else np.zeros(0)
    scale = float(diag[0]) if diag.size > 0 else 0.0
    tol = max(m, n) * np.finfo(float).eps * scale
    r = int(np.sum(diag > tol)) if scale > 0.0 else 0

    if r == 0:
        return np.eye(m), np.zeros((m, n)), np.eye(n)

    R0[r:, :] = 0.0
    M = R0[:r, :]  # r x n, M = [T 0] @ V1.T after RQ-type reduction

    Qh, Rh = householder_reflection(M.T)  # M.T = Qh @ Rh, Qh is n x n
    S1 = Rh[:r, :r]
    T = S1.T  # lower triangular r x r

    R = np.zeros((m, n), dtype=float)
    R[:r, :r] = T

    Pmat = np.eye(n)[:, perm]
    V = Pmat @ Qh
    U = Q
    return U, R, V
