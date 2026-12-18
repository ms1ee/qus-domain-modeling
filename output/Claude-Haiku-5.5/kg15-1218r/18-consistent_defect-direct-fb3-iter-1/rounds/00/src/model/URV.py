import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """
    URV decomposition.

    For an m x n matrix with m >= n, returns (U, R, V) such that
    A = U @ R @ V.T, where U (m x m) and V (n x n) are orthogonal and
    R (m x n) is upper trapezoidal.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape
    if m < n:
        raise ValueError("URV decomposition requires a matrix with rows >= columns")
    if n == 0:
        return np.eye(m), np.zeros((m, 0)), np.zeros((0, 0))

    # Step 1: A = U1 @ R1 (Householder QR)
    U1, R1 = householder_reflection(A)
    R11 = R1[:n, :]  # n x n upper triangular block

    # Step 2: flip the lower-triangular transpose into upper form and
    # decompose again: J R11^T J = Q2 R2  =>  R11 = (J R2^T J) (J Q2^T J)
    J = np.eye(n)[::-1]
    Q2, R2 = householder_reflection(J @ R11.T @ J)
    Lu = J @ R2.T @ J          # upper triangular
    Wt = J @ Q2.T @ J          # orthogonal, equals V.T

    R = np.zeros((m, n))
    R[:n, :] = np.triu(Lu)
    V = Wt.T
    U = U1
    return U, R, V
