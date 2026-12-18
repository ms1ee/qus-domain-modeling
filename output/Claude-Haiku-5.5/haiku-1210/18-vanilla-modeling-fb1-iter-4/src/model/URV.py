"""URV decomposition: A = U @ R @ V.T with U and V orthogonal."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute the URV decomposition A = U @ R @ V.T.

    A has shape (m, n). Returns:
      - U: orthogonal (m, m)
      - R: (m, n), lower triangular in its leading block (rank-revealing form)
      - V: orthogonal (n, n)
    The construction first computes A = Q1 @ R1 via Householder reduction,
    then reduces R1.T = Q2 @ R2, which yields R1 = R2.T @ Q2.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")
    m, n = A.shape

    U, R1 = householder_reflection(A)          # U: m x m, R1: m x n
    Q2, R2 = householder_reflection(R1[:min(m, n), :].T
                                    if False else R1.T)  # Q2: n x n, R2: n x m
    R = R2.T                                    # m x n
    V = Q2                                      # n x n
    return U, R, V
