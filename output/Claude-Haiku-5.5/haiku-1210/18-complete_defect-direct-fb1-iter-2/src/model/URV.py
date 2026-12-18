import numpy as np

from model.HouseHold import householder_reflection


def _square_urv(S):
    """URV decomposition of a square matrix S = U @ R @ V.T (R upper triangular).

    Method: QR of S gives S = Q1 @ R1; then RQ of R1 gives R1 = T @ Qt, computed
    through a QR factorization of the flipped transpose of R1.
    """
    n = S.shape[0]
    if n == 0:
        return np.eye(0), np.zeros((0, 0)), np.eye(0)

    Q1, R1 = householder_reflection(S)

    # RQ step: R1 = T @ Qt
    N = R1.T[::-1, ::-1]
    Qp, Rp = householder_reflection(N)
    L = Rp[::-1, ::-1]          # lower triangular
    Q_L = Qp[::-1, ::-1]        # orthogonal

    T = np.triu(L.T)            # upper triangular
    Qt = Q_L.T                  # orthogonal, R1 = T @ Qt

    return Q1, T, Qt.T


def URV_factorization(A):
    """URV decomposition.

    Returns (U, R, V) with U and V orthogonal, R upper triangular (for square
    input; upper-trapezoidal shape otherwise), and A = U @ R @ V.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")
    m, n = A.shape

    if m == n:
        return _square_urv(A)

    Q1, R1 = householder_reflection(A)   # A = Q1 @ R1, R1 is m x n upper trapezoidal

    if m > n:
        # R1 = [R11; 0] with R11 n x n
        U2, R2, V2 = _square_urv(R1[:n, :])
        U = Q1 @ np.block([
            [U2, np.zeros((n, m - n))],
            [np.zeros((m - n, n)), np.eye(m - n)],
        ])
        R = np.zeros((m, n))
        R[:n, :] = R2
        V = V2
        return U, R, V

    # m < n: R1 = [R11 R12] with R11 m x m
    U2, R2, V2 = _square_urv(R1[:, :m])
    R12 = R1[:, m:]
    U = Q1 @ U2
    R = np.hstack([R2, U2.T @ R12])
    V = np.block([
        [V2, np.zeros((m, n - m))],
        [np.zeros((n - m, m)), np.eye(n - m)],
    ])
    return U, R, V
