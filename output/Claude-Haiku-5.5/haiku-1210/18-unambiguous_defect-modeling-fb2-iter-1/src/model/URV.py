"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV decomposition A = U @ R @ V.T.

    The factorization is obtained by two Householder QR decompositions:
    first A.T = Q2 @ R2 (so A = R2.T @ Q2.T with R2.T lower triangular),
    then R2.T = Q3 @ R3 (so A = Q3 @ R3 @ Q2.T).

    Args:
        A: matrix of shape (m, n).

    Returns:
        (U, R, V) where U is (m, m) orthogonal, R is (m, n) upper triangular,
        and V is (n, n) orthogonal, such that A = U @ R @ V.T.

    Raises:
        ValueError: if A is not 2-D.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError(f"URV decomposition requires a 2-D matrix, got ndim={A.ndim}.")

    Q2, R2 = householder_reflection(A.T)   # A.T = Q2 @ R2
    L = R2.T                               # A = L @ Q2.T, L is m x n lower-trapezoidal
    U, R, _ = _qr_pair(L)                  # L = U @ R
    V = Q2
    return U, R, V


def _qr_pair(L):
    """Helper returning (Q, R, None) from a Householder QR of L."""
    Q, R = householder_reflection(L)
    return Q, R, None
