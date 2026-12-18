"""URV decomposition: A = U @ R @ V.T with orthogonal U and V."""

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal. R (m x n) is lower triangular
    (upper-left block structure is preserved in the sense of a two-sided
    orthogonal reduction), obtained by a QR factorization of A followed by
    a QR factorization of the transpose of the resulting triangular factor.
    """
    # A = Q1 @ R1
    U, R1 = householder_reflection(A)
    # R1^T = Q2 @ R2  =>  R1 = R2^T @ Q2^T
    Q2, R2 = householder_reflection(R1.T)
    V = Q2
    R = R2.T
    return U, R, V
