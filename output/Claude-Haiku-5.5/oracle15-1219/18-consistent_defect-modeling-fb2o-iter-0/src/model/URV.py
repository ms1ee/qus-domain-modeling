"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R lower triangular."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV decomposition A = U @ R @ V.T.

    Method: a Householder QR of A gives A = Q1 @ R1; a Householder QR of
    R1.T gives R1.T = Q2 @ R2, hence R1 = R2.T @ Q2.T and
    A = (Q1) @ (R2.T) @ (Q2).T. R = R2.T is lower triangular (rank-revealing form).

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    (U, R, V) : U is (m, m), R is (m, n) lower trapezoidal, V is (n, n), A = U @ R @ V.T
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix.")

    U, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)
    R = R2.T
    V = Q2
    return U, R, V
