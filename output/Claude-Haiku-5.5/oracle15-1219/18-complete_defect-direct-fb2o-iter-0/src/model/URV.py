"""URV decomposition: A = U @ R @ V.T with U, V orthogonal."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    The factorization is built from two Householder QR decompositions:
      A   = Q1 @ R1                 (R1 upper trapezoidal)
      R1.T = Q2 @ R2                (R2 upper trapezoidal)
    so A = Q1 @ L @ Q2.T with L = R2.T lower trapezoidal. Flipping L
    with the reversal permutations Jm, Jn gives an upper triangular
    (for square A) R = Jm @ L @ Jn, with U = Q1 @ Jm and V = Q2 @ Jn.

    Returns (U, R, V) with A = U @ R @ V.T, U (m x m) and V (n x n)
    orthogonal, R (m x n) upper trapezoidal for square and wide matrices.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix")
    m, n = A.shape

    Q1, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)
    L = R2.T  # m x n, lower trapezoidal

    Jm = np.eye(m)[:, ::-1]
    Jn = np.eye(n)[:, ::-1]

    R = Jm @ L @ Jn
    U = Q1 @ Jm
    V = Q2 @ Jn
    return U, R, V
