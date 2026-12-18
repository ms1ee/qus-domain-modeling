"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R upper-triangular."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute the URV factorization of A.

    Returns (U, R, V) such that A = U @ R @ V.T, where U (m x m) and
    V (n x n) are orthogonal and R (m x n) is upper-triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Input must be a 2-D matrix.")

    # Step 1: A^T = Q1 @ R1  ->  A = R1^T @ Q1^T  (R1^T is lower-triangular)
    Q1, R1 = householder_reflection(A.T)
    V = Q1
    L = R1.T

    # Step 2: L = U @ R  with R upper-triangular
    U, R = householder_reflection(L)

    return U, R, V
