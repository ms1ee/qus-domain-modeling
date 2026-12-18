"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R upper trapezoidal."""

import numpy as np

from model.HouseHold import householder_reflection


def _reverse(M):
    """Reverse both row and column order (multiplication by exchange matrices)."""
    return M[::-1, ::-1]


def _rq(B):
    """Factor B (m x n, m <= n) as B = T @ W, with T upper trapezoidal and W orthogonal.

    Uses a QR factorization of the transposed, doubly reversed matrix.
    """
    m, n = B.shape
    M = _reverse(B)                      # K_m B K_n
    Qp, Rp = np.linalg.qr(M.T, mode="complete")
    L = Rp.T                             # lower trapezoidal, m x n
    Qlq = Qp.T                           # orthogonal, n x n
    T = _reverse(L)                      # upper trapezoidal, m x n
    W = _reverse(Qlq)                    # orthogonal, n x n
    return T, W


def URV_factorization(A):
    """Compute a URV decomposition A = U @ R @ V.T.

    Returns (U, R, V) where U and V are orthogonal and R is upper trapezoidal.
    """
    A = np.asarray(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a two-dimensional matrix")
    m, n = A.shape

    if m >= n:
        # A = Q1 @ R1, R1 has zero rows n..m-1; factor the leading n x n block.
        Q1, R1 = householder_reflection(A)
        top = R1[:n, :]
        T, W = _rq(top)                  # top = T @ W, both n x n
        R = np.zeros((m, n))
        R[:n, :] = T
        U = Q1
        V = W.T
    else:
        # Wide matrix: factor directly as A = I @ T @ W.
        T, W = _rq(A)
        U = np.eye(m)
        R = T
        V = W.T

    return U, R, V
