import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """URV decomposition: A = U @ R @ V.T.

    Requires rows >= columns. Returns (U, R, V) where U (m x n) has orthonormal
    columns, R (n x n) is upper triangular and V (n x n) is orthogonal.
    Computed as a Householder QR of A followed by an RQ-type factorization of
    the resulting triangular factor (via a flipped Householder QR).
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("URV factorization requires rows >= columns")

    # Step 1: A = Q1 @ R1 (Householder QR), reduced form.
    Q1, R1_full = householder_reflection(A)
    U = Q1[:, :n]
    R1 = R1_full[:n, :]

    # Step 2: R1 = T @ V.T with T upper triangular, V orthogonal.
    # Flip J = reversal matrix. Let B = J @ R1.T @ J (upper triangular).
    J = np.fliplr(np.eye(n))
    B = J @ R1.T @ J
    Q2, R2 = householder_reflection(B)
    Q2 = Q2[:, :n]
    R2 = R2[:n, :n]
    # R1.T = J @ Q2 @ R2 @ J  =>  R1 = J @ R2.T @ Q2.T @ J
    T = J @ R2.T @ J          # upper triangular
    V = J @ Q2 @ J            # orthogonal
    # R1 = T @ V.T
    R = np.triu(T)
    return U, R, V
