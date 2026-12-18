import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """URV decomposition: A = U @ R @ V.T.

    Returns (U, R, V):
      - rows >= columns: U is m x n with orthonormal columns, R is n x n upper
        triangular, V is n x n orthogonal.
      - rows < columns: U is m x m orthogonal, R is m x n upper trapezoidal,
        V is n x n orthogonal.
    Computed by a Householder QR of A followed by an RQ-type factorization of
    the leading triangular block (via a flipped Householder QR).
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")
    m, n = A.shape

    if m >= n:
        # Step 1: A = Q1 @ R1 (Householder QR), reduced form.
        Q1, R1_full = householder_reflection(A)
        U = Q1[:, :n]
        R1 = R1_full[:n, :]

        # Step 2: R1 = T @ V.T with T upper triangular, V orthogonal.
        J = np.fliplr(np.eye(n))
        B = J @ R1.T @ J              # upper triangular
        Q2, R2 = householder_reflection(B)
        Q2 = Q2[:, :n]
        R2 = R2[:n, :n]
        T = J @ R2.T @ J              # upper triangular
        V = J @ Q2 @ J                # orthogonal
        R = np.triu(T)
        return U, R, V

    # Wide case (m < n): A = Q1 @ [T1 | T2], T1 is m x m upper triangular.
    Q1, R1 = householder_reflection(A)          # Q1: m x m, R1: m x n
    T1 = R1[:, :m]
    T2 = R1[:, m:]

    J = np.fliplr(np.eye(m))
    B = J @ T1.T @ J                             # upper triangular
    Q2, R2 = householder_reflection(B)           # m x m each
    T = J @ R2.T @ J                             # upper triangular
    V1 = J @ Q2 @ J                              # orthogonal

    # [T1 | T2] = [T | T2] @ diag(V1.T, I)
    R = np.hstack([np.triu(T), T2])
    V = np.zeros((n, n))
    V[:m, :m] = V1
    V[m:, m:] = np.eye(n - m)
    U = Q1
    return U, R, V
