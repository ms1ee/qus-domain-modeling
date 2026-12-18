import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """
    URV decomposition.

    For an m x n matrix, returns (U, R, V) such that A = U @ R @ V.T, where
    U (m x m) and V (n x n) are orthogonal and R (m x n) is upper trapezoidal.
    Works for tall, square and wide matrices.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape
    k = min(m, n)
    if k == 0:
        return np.eye(m), np.zeros((m, n)), np.eye(n)

    # Step 1: A = U1 @ R1 (Householder QR), R1 is m x n upper trapezoidal
    U1, R1 = householder_reflection(A)
    R11 = R1[:k, :k]  # k x k upper triangular block
    R12 = R1[:k, k:]  # remaining columns (empty when m >= n)

    # Step 2: J R11^T J = Q2 R2  =>  R11 = (J R2^T J) (J Q2^T J)
    J = np.eye(k)[::-1]
    Q2, R2 = householder_reflection(J @ R11.T @ J)
    Lu = J @ R2.T @ J          # upper triangular k x k
    Wt = J @ Q2.T @ J          # orthogonal k x k, block of V.T

    R = np.zeros((m, n))
    R[:k, :k] = np.triu(Lu)
    R[:k, k:] = R12

    # V.T = blockdiag(Wt, I_{n-k})
    V = np.eye(n)
    V[:k, :k] = Wt.T
    U = U1
    return U, R, V
