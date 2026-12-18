"""URV decomposition: A = U @ R @ V.T with orthogonal U and V and
R lower trapezoidal (zeros above the main diagonal)."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    Strategy: a Householder QR of A gives A = Q1 @ R1 (R1 upper trapezoidal).
    A second Householder QR of R1.T gives R1.T = Q2 @ R2, hence
    R1 = R2.T @ Q2.T and A = (Q1) @ (R2.T) @ (Q2.T).
    So U = Q1, R = R2.T (lower trapezoidal), V = Q2.

    Returns (U, R, V) as numpy arrays; U is m x m, R is m x n, V is n x n.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix.")

    Q1, R1 = householder_reflection(A)          # A = Q1 @ R1
    Q2, R2 = householder_reflection(R1.T)       # R1.T = Q2 @ R2
    U = Q1
    R = R2.T
    V = Q2
    return U, R, V
