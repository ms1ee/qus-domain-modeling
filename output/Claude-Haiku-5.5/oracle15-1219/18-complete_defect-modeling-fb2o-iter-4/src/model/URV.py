import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """URV factorization: A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal and R (m x n) is upper trapezoidal.
    Computed with two Householder QR steps (the second on the transposed
    triangular factor) followed by reversal of row/column order so that the
    middle factor becomes upper trapezoidal.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")
    m, n = A.shape

    Q1, R1 = householder_reflection(A)

    if m >= n:
        # R1 = [Rt; 0] with Rt upper triangular n x n.
        Rt = R1[:n, :]
        Q2, R2 = householder_reflection(Rt.T)  # Rt.T = Q2 @ R2
        Jn = np.eye(n)[::-1]
        U = Q1.copy()
        U[:, :n] = Q1[:, :n] @ Jn
        R = np.zeros((m, n))
        R[:n, :] = Jn @ R2.T @ Jn
        V = Q2 @ Jn
    else:
        # R1 is m x n upper trapezoidal with m < n.
        Q2, R2 = householder_reflection(R1.T)  # R1.T = Q2 @ R2, R2 is n x m
        Jm = np.eye(m)[::-1]
        Jn = np.eye(n)[::-1]
        U = Q1 @ Jm
        R = Jm @ R2.T @ Jn
        V = Q2 @ Jn

    return U, np.triu(R), V
