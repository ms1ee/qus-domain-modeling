import numpy as np

from .HouseHold import householder_reflection


def _pivoted_qr(A):
    """Householder QR with column pivoting: A[:, perm] = Q @ R."""
    m, n = A.shape
    R = A.copy()
    Q = np.eye(m)
    perm = np.arange(n)

    for k in range(min(m, n)):
        norms = np.linalg.norm(R[k:, k:], axis=0)
        p = k + int(np.argmax(norms))
        if p != k:
            R[:, [k, p]] = R[:, [p, k]]
            perm[[k, p]] = perm[[p, k]]

        x = R[k:, k]
        nx = np.linalg.norm(x)
        if nx == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * nx
        v = x.copy()
        v[0] -= alpha
        vn = np.linalg.norm(v)
        if vn == 0.0:
            continue
        v /= vn
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    R = np.triu(R)
    return Q, R, perm


def URV_factorization(A):
    """URV decomposition.

    Returns (U, R, V) such that A = U @ R @ V.T, where U (m x m) and
    V (n x n) are orthogonal and R (m x n) has its nonzero block in the
    leading r x r submatrix (r = numerical rank), with zero rows below r.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")
    m, n = A.shape

    Q, R, perm = _pivoted_qr(A)
    Pm = np.eye(n)[:, perm]  # A @ Pm == A[:, perm]

    diag = np.abs(np.diag(R))
    if diag.size == 0 or diag[0] == 0.0:
        return Q, np.zeros((m, n)), Pm

    tol = max(m, n) * np.finfo(float).eps * diag[0]
    r = 0
    while r < diag.size and diag[r] > tol:
        r += 1

    if r == 0:
        return Q, np.zeros((m, n)), Pm

    # Leading r rows of the pivoted R: B = [R11 R12], upper trapezoidal.
    B = R[:r, :]
    # B.T = Z @ T  =>  B = T.T @ Z.T
    Z, T = householder_reflection(B.T)
    T1 = T[:r, :r]

    R_new = np.zeros((m, n))
    R_new[:r, :r] = T1.T

    U = Q
    V = Pm @ Z
    return U, R_new, V
