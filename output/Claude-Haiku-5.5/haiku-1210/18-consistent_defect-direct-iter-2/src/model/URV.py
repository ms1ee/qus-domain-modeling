"""URV decomposition: A = U @ R @ V.T with R lower triangular."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute the URV factorization A = U @ R @ V.T.

    Method: a QR factorization A = Q1 R1 is computed, then a QR factorization
    of R1.T gives R1.T = Q2 R2, so R1 = R2.T @ Q2.T. Hence
    U = Q1, R = R2.T (lower triangular) and V = Q2 (both orthogonal).
    Returns (U, R, V) as numpy arrays.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("input must be a 2-D matrix")

    U, R1 = householder_reflection(A)
    V, R2 = householder_reflection(R1.T)
    R = R2.T
    R[np.abs(R) < 1e-12] = 0.0
    return U, R, V
