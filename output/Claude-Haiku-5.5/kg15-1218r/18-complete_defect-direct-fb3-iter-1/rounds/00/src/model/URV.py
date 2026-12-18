"""URV decomposition: A = U @ R @ V.T with R upper trapezoidal."""

import numpy as np

from model.HouseHold import householder_reflection


def _reverse_permutation(k):
    """Return the k x k exchange (reversal) matrix J."""
    return np.eye(k, dtype=float)[::-1]


def URV_factorization(A):
    """
    Compute the URV decomposition of A such that A = U @ R @ V.T, where
    U (m x m) and V (n x n) are orthogonal and R (m x n) is upper trapezoidal.

    Method:
      1. A = Q1 @ R1                     (Householder QR)
      2. R1.T = Q2 @ R2                  (Householder QR)
      3. R2.T is lower trapezoidal, so R2.T = Jm @ T @ Jn with T upper trapezoidal
         (Jm, Jn are exchange matrices).
      4. Hence A = (Q1 @ Jm) @ T @ (Q2 @ Jn).T, i.e. U = Q1 Jm, R = T, V = Q2 Jn.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix.")
    m, n = A.shape

    Q1, R1 = householder_reflection(A)          # Q1: m x m, R1: m x n
    Q2, R2 = householder_reflection(R1.T)       # Q2: n x n, R2: n x m
    Jm = _reverse_permutation(m)
    Jn = _reverse_permutation(n)

    T = Jm @ R2.T @ Jn                          # m x n, upper trapezoidal
    U = Q1 @ Jm
    V = Q2 @ Jn
    # Clean numerical noise below the diagonal.
    for j in range(n):
        for i in range(j + 1, m):
            T[i, j] = 0.0
    return U, T, V
