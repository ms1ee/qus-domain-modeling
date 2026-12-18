"""URV decomposition: A = U @ R @ V.T with R upper triangular."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    For an m x n matrix with m >= n, returns (U, R, V) where U is m x n with
    orthonormal columns, R is n x n upper triangular, and V is n x n orthogonal.
    For m < n, the matrix is padded with zero rows to a square n x n matrix,
    decomposed, and U is truncated to its first m rows so that A = U @ R @ V.T
    still holds exactly (in that case U has shape m x n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix.")
    m, n = A.shape
    if m == 0 or n == 0:
        raise ValueError("URV factorization requires a non-empty matrix.")

    if m < n:
        padded = np.vstack([A, np.zeros((n - m, n))])
        U, R, V = URV_factorization(padded)
        return U[:m, :], R, V

    # Step 1: A = Q1 @ R1 (Householder QR).
    Q1, R1 = householder_reflection(A)
    Q1n = Q1[:, :n]
    T = R1[:n, :]  # n x n upper triangular, A = Q1n @ T

    # Step 2: T.T = Q2 @ R2, so T = R2.T @ Q2.T = L @ Q2.T with L lower triangular.
    Q2, R2 = householder_reflection(T.T)
    L = R2.T

    # Step 3: reverse ordering with exchange matrix J to make the middle factor upper triangular.
    J = np.eye(n)[::-1]
    U = Q1n @ J
    R = J @ L @ J
    V = Q2 @ J
    R = np.triu(R)
    return U, R, V
