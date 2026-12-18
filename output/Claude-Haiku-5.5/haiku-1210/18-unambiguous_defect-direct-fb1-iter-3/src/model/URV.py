"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R upper triangular."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute the URV decomposition A = U @ R @ V.T.

    Returns (U, R, V) where U (m x m) and V (n x n) are orthogonal and R
    (m x n) is upper triangular.

    Method:
      1. Householder QR:  A = U1 @ R1.
      2. Take the leading k = min(m, n) rows S of R1 and compress them from
         the right with a second Householder QR applied to a row-flipped
         transpose, giving S = T @ V.T with T upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape
    k = min(m, n)

    U, R1 = householder_reflection(A)
    S = R1[:k, :]  # k x n

    Jn = np.fliplr(np.eye(n))
    Jk = np.fliplr(np.eye(k))

    X = Jn @ S.T @ Jk              # n x k
    Qp, Rp = householder_reflection(X)  # Qp: n x n, Rp: n x k (upper)
    V = Jn @ Qp @ Jn               # n x n orthogonal
    Y = Jn @ Rp @ Jk               # n x k (lower)
    T = Y.T                        # k x n (upper)

    R = np.zeros((m, n))
    R[:k, :] = np.triu(T)
    return U, R, V
