"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from .HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV decomposition of A.

    Returns (U, R, V) with U (m x m) and V (n x n) orthogonal, R (m x n)
    upper triangular, and A = U @ R @ V.T.

    Construction (three Householder QR steps):
      1. A      = U1 @ R1          (QR of A)
      2. R1.T   = Q2 @ R2          (QR of R1 transposed)
         => R1  = R2.T @ Q2.T      with R2.T lower-trapezoidal
      3. R2.T   = U2 @ R3          (QR of the lower-trapezoidal factor)
    Hence A = (U1 @ U2) @ R3 @ Q2.T, so U = U1 @ U2, R = R3, V = Q2.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix.")
    m, n = A.shape
    if m == 0 or n == 0:
        raise ValueError("URV_factorization requires a non-empty matrix.")

    U1, R1 = householder_reflection(A)           # U1: m x m, R1: m x n
    Q2, R2 = householder_reflection(R1.T)        # Q2: n x n, R2: n x m
    L = R2.T                                     # m x n, lower-trapezoidal
    U2, R3 = householder_reflection(L)           # U2: m x m, R3: m x n

    U = U1 @ U2
    R = np.triu(R3)
    V = Q2
    return U, R, V
