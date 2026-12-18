import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """URV factorization.

    Returns (U, R, V) with U (m x m) and V (n x n) orthogonal, R (m x n)
    upper triangular, and A = U @ R @ V.T.

    Computation: a Householder QR of A.T gives A.T = Q1 @ R1, so
    A = (R1.T) @ Q1.T. A Householder QR of the lower-trapezoidal R1.T
    gives R1.T = U @ R, which yields A = U @ R @ Q1.T with V = Q1.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a two-dimensional matrix")

    Q1, R1 = householder_reflection(A.T)   # Q1: n x n, R1: n x m
    L = R1.T                                # m x n, A = L @ Q1.T
    U, R = householder_reflection(L)        # U: m x m, R: m x n
    V = Q1
    return U, R, V
