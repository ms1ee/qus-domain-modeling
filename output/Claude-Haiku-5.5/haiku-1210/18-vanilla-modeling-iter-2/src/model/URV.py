"""URV decomposition: A = U @ R @ V.T with orthogonal U, V and triangular R."""
import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal; R (m x n) is lower triangular.
    Computed by a Householder QR of A followed by a Householder QR of R1.T.
    """
    M = np.array(A, dtype=float)
    if M.ndim != 2:
        raise ValueError("matrix must be 2-D")
    if M.size == 0:
        raise ValueError("matrix must be non-empty")

    U, R1 = householder_reflection(M)          # A = U @ R1, R1 upper triangular m x n
    V, R2t = householder_reflection(R1.T)      # R1.T = V @ R2t, R2t upper triangular n x m
    R = R2t.T                                  # R1 = R @ V.T, R lower triangular m x n
    return U, np.tril(R), V
