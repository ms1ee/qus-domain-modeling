"""URV decomposition: A = U @ R @ V.T with U and V orthogonal.

Construction:
    1. Householder QR of A:        A = Q1 @ R1          (R1 upper trapezoidal)
    2. Householder QR of R1^T:     R1^T = Q2 @ R2       (R2 upper trapezoidal)
    3. Hence A = Q1 @ R2^T @ Q2^T, so U = Q1, R = R2^T, V = Q2.
R is lower trapezoidal (ULV-type orthogonal reduction), and A = U @ R @ V.T holds.
"""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute the URV factorization A = U @ R @ V.T.

    Returns:
        (U, R, V) with U (m x m) and V (n x n) orthogonal, R (m x n) trapezoidal,
        and A = U @ R @ V.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")
    if A.shape[0] == 0 or A.shape[1] == 0:
        raise ValueError("matrix is empty")

    U, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)
    R = R2.T
    V = Q2
    return U, R, V
