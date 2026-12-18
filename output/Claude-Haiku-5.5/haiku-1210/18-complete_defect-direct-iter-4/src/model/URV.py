"""URV decomposition: A = U @ R @ V.T with U and V orthogonal and R upper triangular."""

import numpy as np

from model.HouseHold import householder_qr


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    U is m x m orthogonal, V is n x n orthogonal and R is m x n upper
    triangular (with its nonzero part in the leading n x n block).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")
    m, n = A.shape

    if m < n:
        # Work on the transpose: A^T = U2 R2 V2^T  =>  A = V2 R2^T U2^T
        U2, R2, V2 = URV_factorization(A.T)
        return V2, R2.T, U2

    # Step 1: A = Q1 [R1; 0]
    Q1, R1full = householder_qr(A)
    R1 = R1full[:n, :]

    # Step 2: R1 = L W^T with L = R2^T lower triangular (from QR of R1^T)
    W, R2 = householder_qr(R1.T)
    L = R2.T

    # Step 3: L = Q3 R3 (upper triangular R3)
    Q3, R3 = householder_qr(L)

    U = Q1.copy()
    U[:, :n] = Q1[:, :n] @ Q3

    R = np.zeros((m, n))
    R[:n, :] = np.triu(R3)

    V = W
    return U, R, V
