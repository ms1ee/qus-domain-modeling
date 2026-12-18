"""URV decomposition: A = U @ R @ V.T with U and V orthogonal."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal. R (m x n) is triangular in the
    sense of the upper-trapezoidal structure obtained by two Householder
    reductions with row/column reversal (upper triangular for square A).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")
    m, n = A.shape

    # Step 1: A = Q1 @ R1 (R1 upper trapezoidal).
    Q1, R1 = householder_reflection(A)

    # Step 2: reverse both axes of R1^T and factor it again:
    # W = Jn @ R1.T @ Jm = Q2 @ R2
    Jm = np.eye(m)[::-1]
    Jn = np.eye(n)[::-1]
    W = Jn @ R1.T @ Jm
    Q2, R2 = householder_reflection(W)

    # Step 3: assemble the triangular factor and the right orthogonal factor.
    #   R1 = Jm @ R2.T @ Q2.T @ Jn
    #   A  = Q1 @ (Jm @ R2.T @ Jn) @ (Jn @ Q2 @ Jn).T
    U = Q1
    R = Jm @ R2.T @ Jn
    V = Jn @ Q2 @ Jn

    R = np.array(R, dtype=float)
    return U, R, V
