"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R lower triangular."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a thin URV factorization A = U @ R @ V.T.

    Method: Householder QR of A gives A = Q1 @ R1. A second Householder QR of
    the transpose of the leading k rows of R1 yields a lower triangular core.

    Returns (U, R, V) where U is (m, k), R is (k, k) lower triangular,
    V is (n, k) with orthonormal columns, and k = min(m, n).
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    Q1, R1 = householder_reflection(A)
    Rk = R1[:k, :]                      # k x n, A = Q1[:, :k] @ Rk
    Q2, R2 = householder_reflection(Rk.T)  # Rk.T is n x k, n >= k

    T = R2[:k, :k].T                    # lower triangular k x k
    U = Q1[:, :k]
    V = Q2[:, :k]
    # Verify structure: Rk = T @ V.T; A = U @ T @ V.T.
    return U, T, V
