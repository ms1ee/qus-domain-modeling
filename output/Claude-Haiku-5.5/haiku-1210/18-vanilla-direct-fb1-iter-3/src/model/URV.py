"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R upper trapezoidal."""

import numpy as np

from model.HouseHold import householder_reflection


def _rq_square(B):
    """RQ-type decomposition of a square matrix.

    Returns (T, V) with B = T @ V.T, T upper triangular, V orthogonal.
    Computed via a QR decomposition of the flipped transpose.
    """
    k = B.shape[0]
    J = np.eye(k)[::-1]
    Y = J @ B.T @ J
    Qy, Ry = householder_reflection(Y)
    T = np.triu(J @ Ry.T @ J)
    V = J @ Qy @ J
    return T, V


def URV_factorization(A):
    """Compute A = U @ R @ V.T.

    Returns (U, R, V) where U is m x m orthogonal, R is m x n upper
    trapezoidal, and V is n x n orthogonal.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    # Step 1: A = Q1 @ R1 (Householder QR).
    Q1, R1 = householder_reflection(A)

    # Step 2: make the leading k x k block upper triangular from the right.
    B = R1[:k, :k]
    T, Vb = _rq_square(B)

    W = np.eye(n, dtype=float)
    W[:k, :k] = Vb

    R = R1 @ W
    R[:k, :k] = T
    R = np.triu(R)

    return Q1, R, W
