"""URV decomposition: A = U @ R @ V.T with R upper trapezoidal."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute A = U @ R @ V.T.

    Method:
      1. Householder QR of A:           A = Q1 @ R1
      2. Householder QR of R1.T:        R1.T = Q2 @ R2  (so R1 = R2.T @ Q2.T)
      3. Reverse rows/columns of the lower-trapezoidal R2.T with exchange
         matrices Pm, Pn to obtain an upper-trapezoidal R:
            R = Pm @ R2.T @ Pn,   U = Q1 @ Pm,   V = Q2 @ Pn
         Then U @ R @ V.T = Q1 @ R2.T @ Q2.T = A.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    U : ndarray, shape (m, m)   orthogonal
    R : ndarray, shape (m, n)   upper trapezoidal
    V : ndarray, shape (n, n)   orthogonal
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix")
    m, n = A.shape

    Q1, R1 = householder_reflection(A)          # Q1: m x m, R1: m x n
    Q2, R2 = householder_reflection(R1.T)       # Q2: n x n, R2: n x m

    Pm = np.eye(m)[::-1]
    Pn = np.eye(n)[::-1]

    L = R2.T                                    # m x n, lower trapezoidal
    R = Pm @ L @ Pn                             # m x n, upper trapezoidal
    U = Q1 @ Pm
    V = Q2 @ Pn
    return U, R, V
