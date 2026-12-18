import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """URV decomposition of a square matrix.

    Returns (U, R, V) with U and V orthogonal, R upper triangular, and
    A = U @ R @ V.T.

    Method: a QR factorization A = Q1 @ R1 is computed first, followed by an
    RQ factorization R1 = R @ Q2 (obtained from a QR factorization of the
    flipped transpose of R1). Then U = Q1 and V = Q2.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")
    m, n = A.shape
    if m != n:
        raise ValueError("URV factorization requires a square matrix")

    Q1, R1 = householder_reflection(A)

    # RQ step: R1 = T @ Qt, computed through QR of the flipped R1^T
    N = R1.T[::-1, ::-1]
    Qp, Rp = householder_reflection(N)
    L = Rp[::-1, ::-1]          # lower triangular, L = (J Rp J)
    Q_L = Qp[::-1, ::-1]        # orthogonal, Q_L = (J Qp J)

    T = L.T                     # upper triangular
    Qt = Q_L.T                  # orthogonal, R1 = T @ Qt

    U = Q1
    R = np.triu(T)
    V = Qt.T
    return U, R, V
