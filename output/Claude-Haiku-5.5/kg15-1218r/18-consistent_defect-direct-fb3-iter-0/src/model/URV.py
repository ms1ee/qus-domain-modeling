import numpy as np

from model.HouseHold import householder_qr


def URV_factorization(A):
    """
    URV factorization: A = U @ R @ V.T

    U is m x m orthogonal, V is n x n orthogonal, and R is m x n lower
    triangular (URV-type decomposition obtained from two Householder QR passes:
    A = Q1 R1, R1^T = Q2 R2  =>  A = Q1 R2^T Q2^T).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")

    Q1, R1 = householder_qr(A)          # A = Q1 @ R1
    Q2, R2 = householder_qr(R1.T)       # R1.T = Q2 @ R2
    U = Q1
    R = R2.T                            # m x n, lower triangular
    V = Q2
    return U, R, V
