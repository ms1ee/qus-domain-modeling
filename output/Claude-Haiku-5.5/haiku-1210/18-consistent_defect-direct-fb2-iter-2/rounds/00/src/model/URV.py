"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R upper triangular."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Return (U, R, V) with A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal; R (m x n) is upper triangular
    in the sense of the URV form produced by two Householder QR passes.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("input must be a 2-D matrix")

    # Step 1: A = Q1 @ M  (M = R1 is m x n upper triangular).
    U, M = householder_reflection(A)

    # Step 2: M^T = Q' @ R' via QR of the exchange-transformed M^T.
    # With J the reversal permutation, K = J M^T J; then
    # M^T = (J Q' J)(J R' J), so M = (J R' J)^T (J Q' J)^T.
    K = M.T[::-1, ::-1]
    Qp, Rp = householder_reflection(K)

    V = Qp[::-1, ::-1]
    L = Rp[::-1, ::-1]
    R = L.T

    return U, R, V
