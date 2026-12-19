"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R triangular."""

import numpy as np

from .HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization of A.

    Two successive Householder QR decompositions are used:
        A = U1 @ R1            (QR of A)
        R1.T = V @ R2          (QR of R1 transposed)
    giving A = U1 @ R2.T @ V.T, so R = R2.T is triangular (lower).

    Returns (U, R, V) with A = U @ R @ V.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")

    U, R1 = householder_reflection(A)
    V, R2 = householder_reflection(R1.T)
    R = R2.T
    return U, np.array(R, dtype=float), V
