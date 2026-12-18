"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R upper trapezoidal."""

import numpy as np

from model.HouseHold import householder_reflection


def _rq_upper(X):
    """Factor X (p x q) as T @ Vt with T upper trapezoidal and Vt orthogonal (q x q).

    Uses a QR decomposition of the flipped transpose:
    with Jp, Jq the exchange (reversal) matrices,
        Jq X^T Jp = Qp Rp  =>  X = (Jp Rp^T Jq)(Jq Qp^T Jq).
    """
    p, q = X.shape
    Jp = np.eye(p)[::-1]
    Jq = np.eye(q)[::-1]
    Z = Jq @ X.T @ Jp
    Qp, Rp = householder_reflection(Z)
    T = Jp @ Rp.T @ Jq
    Vt = Jq @ Qp.T @ Jq
    return np.triu(T), Vt


def URV_factorization(A):
    """Compute the URV decomposition A = U @ R @ V.T.

    Returns (U, R, V) where U is m x m orthogonal, R is m x n upper
    trapezoidal, and V is n x n orthogonal.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix")
    m, n = A.shape

    # Step 1: A = Q1 @ R1 (R1 upper trapezoidal).
    Q1, R1 = householder_reflection(A)

    if m > n:
        # R1 has zero rows below n; apply RQ to the leading n x n block.
        Rtop = R1[:n, :]
        T, Vt = _rq_upper(Rtop)
        R = np.zeros((m, n))
        R[:n, :] = T
    else:
        # Apply RQ directly to the m x n upper trapezoidal R1.
        T, Vt = _rq_upper(R1)
        R = T

    U = Q1
    V = Vt.T
    return U, R, V
