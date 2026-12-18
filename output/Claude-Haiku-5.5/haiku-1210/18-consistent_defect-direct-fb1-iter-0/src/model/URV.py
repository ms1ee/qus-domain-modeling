"""URV decomposition built from two orthogonal reductions."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute A = U R V^T.

    Method: a Householder QR of A gives A = Q1 R1; a Householder QR of R1^T
    gives R1^T = Q2 R2, hence A = Q1 (R2^T) Q2^T. The matrix R = R2^T is
    lower trapezoidal, U = Q1 and V = Q2 are orthogonal.

    Args:
        A: numpy float array of shape (m, n).

    Returns:
        (U, R, V): U (m, m) orthogonal, R (m, n) lower trapezoidal,
        V (n, n) orthogonal, such that A = U @ R @ V.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")

    Q1, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)
    U = Q1
    R = R2.T
    V = Q2
    return U, R, V
