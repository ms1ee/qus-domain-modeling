"""URV decomposition: A = U @ R @ V.T with U and V orthogonal and R upper trapezoidal.

Construction:
  1. Householder QR of A:           A = U1 @ R1                  (R1 upper trapezoidal)
  2. If m <= n, an RQ step on R1 via a flipped Householder QR:
       R1 = R @ W  with R upper trapezoidal and W orthogonal
     Then A = U1 @ R @ W, so V = W.T.
     If m > n, the second step is skipped and V is the identity.
"""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute the URV factorization of A.

    Returns (U, R, V) such that A = U @ R @ V.T, where U (m x m) and V (n x n)
    are orthogonal and R (m x n) is upper trapezoidal.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix")
    m, n = A.shape

    U, R1 = householder_reflection(A)

    if m > n:
        return U, R1, np.eye(n)

    # RQ step on R1 (m x n, m <= n) using a flipped QR decomposition.
    # M = P_n R1^T P_m, where P_k is the k x k reversal permutation.
    M = R1.T[::-1, ::-1].copy()
    Qc, Rc = householder_reflection(M)

    R = Rc.T[::-1, ::-1].copy()
    V = Qc[::-1, ::-1].copy()
    R = np.triu(R) if m == n else R
    return U, R, V
