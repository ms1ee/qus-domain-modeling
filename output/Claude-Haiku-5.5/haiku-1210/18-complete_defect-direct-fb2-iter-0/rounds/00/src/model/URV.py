"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R upper trapezoidal."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization of A (m x n).

    Returns (U, R, V) with U (m x m) and V (n x n) orthogonal, R (m x n) upper
    trapezoidal, and A = U @ R @ V.T.

    Method: a QR factorization A = U1 @ R1 is computed first, then an RQ
    factorization R1 = R @ V.T is obtained by applying a QR factorization to
    the doubly-reversed transpose.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")

    U1, R1 = householder_reflection(A)  # A = U1 @ R1
    m, n = R1.shape

    Jm = np.eye(m)[::-1]
    Jn = np.eye(n)[::-1]

    # C = Jm @ R1 @ Jn; QR of C.T gives C = Rc.T @ Qc.T (Rc.T lower trapezoidal).
    C = Jm @ R1 @ Jn
    Qc, Rc = householder_reflection(C.T)  # Qc: n x n, Rc: n x m

    R = Jm @ Rc.T @ Jn           # upper trapezoidal, m x n
    V_T = Jn @ Qc.T @ Jn         # orthogonal, n x n; R1 = R @ V_T
    V = V_T.T

    return U1, R, V
