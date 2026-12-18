import numpy as np

from .HouseHold import householder_reflection


def URV_factorization(A):
    """URV decomposition.

    Returns (U, R, V) with U of shape m x m and V of shape n x n orthogonal,
    R of shape m x n (lower-triangular-like, i.e. triangular in the leading
    block), and A = U @ R @ V.T.

    Method: Householder QR of A gives A = U T with T upper trapezoidal.
    Then a Householder QR of T^T gives T^T = V R2, hence T = R2^T V^T,
    so R = R2^T and A = U R V^T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix.")

    U, T = householder_reflection(A)
    V, R2 = householder_reflection(T.T)
    R = R2.T
    return U, R, V
