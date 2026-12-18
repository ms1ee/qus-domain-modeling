"""URV decomposition: A = U R V^T with orthogonal U, V and triangular R.

Computed in two Householder stages:
    A = Q1 R1          (QR of A)
    R1^T = Q2 R2       (QR of R1^T)
which gives A = U R V^T with U = Q1, V = Q2 and R = R2^T.
R is lower trapezoidal (triangular in its leading block).
"""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute A = U @ R @ V.T.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    (U, R, V) : U shape (m, m) orthogonal, R shape (m, n) triangular,
                V shape (n, n) orthogonal.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")

    U, R1 = householder_reflection(A)          # A = U R1
    Q2, R2 = householder_reflection(R1.T)      # R1^T = Q2 R2
    R = R2.T                                   # R1 = R2^T Q2^T
    V = Q2

    return U, R, V
