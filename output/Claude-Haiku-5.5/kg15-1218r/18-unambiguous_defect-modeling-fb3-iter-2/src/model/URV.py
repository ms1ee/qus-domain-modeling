"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R upper trapezoidal."""

import numpy as np

from model.HouseHold import householder_reflection


def _rq_upper(X):
    """RQ-style factorization X = R @ Q with R upper trapezoidal and Q orthogonal.

    X must have shape p x q with p <= q.
    Implemented via a QR factorization of the flipped transpose.
    """
    p, q = X.shape
    Y = X.T[::-1, ::-1]  # J_q X^T J_p
    Qp, Rp = householder_reflection(Y)
    R = Rp.T[::-1, ::-1]  # J_p R'^T J_q
    Q = Qp.T[::-1, ::-1]  # J_q Q'^T J_q
    return np.triu(R), Q


def URV_factorization(A):
    """Compute the URV decomposition of A.

    Returns (U, R, V) such that A = U @ R @ V.T, where U and V are orthogonal,
    and R is upper triangular (upper trapezoidal for non-square inputs).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Input must be a 2-D matrix.")
    m, n = A.shape

    # Step 1: A = U1 @ R1 (Householder QR)
    U1, R1 = householder_reflection(A)

    if m >= n:
        # Step 2: square upper triangular block T = R1[:n, :], then T = Rt @ Q
        T = R1[:n, :]
        Rt, Q = _rq_upper(T)
        R = np.zeros((m, n))
        R[:n, :] = Rt
        U = U1
    else:
        # m < n: R1 is m x n upper trapezoidal; R1 = Rt @ Q
        Rt, Q = _rq_upper(R1)
        R = Rt
        U = U1

    V = Q.T
    return U, R, V
