"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    Construction:
      1. A = Q1 R1 (Householder QR), U = Q1 (m x m).
      2. R1^T = Q2 R2 (Householder QR), V = Q2 (n x n).
      3. R = R2^T, which is m x n with lower-triangular structure.
      Hence A = Q1 R1 = Q1 (Q2 R2)^T = U R V^T.

    Parameters
    ----------
    A : array_like, m x n matrix

    Returns
    -------
    (U, R, V) : U is m x m orthogonal, R is m x n, V is n x n orthogonal,
                and A = U @ R @ V.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")

    U, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)
    R = R2.T
    V = Q2
    return U, R, V
