"""URV decomposition: A = U @ R @ V.T with U and V orthogonal and R triangular.

Construction:
  1. Householder QR of A:         A = U1 @ R1
  2. Householder QR of R1^T:      R1^T = Q2 @ R2  =>  R1 = R2^T @ Q2^T
  3. Let L = R2^T, so A = U1 @ L @ Q2^T.
  4. Flip rows/columns with reversal matrices Jm, Jn to make the core upper
     triangular: A = (U1 Jm)(Jm L Jn)(Q2 Jn)^T.
"""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Return (U, R, V) such that A = U @ R @ V.T.

    U is m x m orthogonal, R is m x n upper triangular (upper trapezoidal in
    general), V is n x n orthogonal.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix.")
    m, n = A.shape

    U1, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)
    L = R2.T

    Jm = np.eye(m)[::-1]
    Jn = np.eye(n)[::-1]

    U = U1 @ Jm
    R = Jm @ L @ Jn
    V = Q2 @ Jn
    return U, R, V
