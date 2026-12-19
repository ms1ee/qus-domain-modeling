"""URV decomposition: A = U @ R @ V.T with R having a rank-revealing structure."""

import numpy as np

from model.HouseHold import householder_reflection

_EPS = 1e-12


def URV_factorization(A):
    """
    Compute a URV decomposition.

    Returns (U, R, V) with A = U @ R @ V.T, where U (m x m) and V (n x n)
    are orthogonal and R (m x n) is zero except for its leading
    rank x rank lower-triangular block (rank-revealing structure).

    Method: Householder QR with column pivoting (A P = U R1), followed by a
    QR decomposition of R1^T to compress the rank-r rows.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Matrix must be two-dimensional.")

    m, n = A.shape
    U = np.eye(m)
    perm = np.arange(n)
    total_norm = np.linalg.norm(A)
    tol = max(m, n) * _EPS * total_norm

    rank = 0
    for k in range(min(m, n)):
        col_norms = np.sqrt(np.sum(A[k:, k:] ** 2, axis=0))
        p = k + int(np.argmax(col_norms))
        if col_norms[p - k] <= tol:
            break
        if p != k:
            A[:, [k, p]] = A[:, [p, k]]
            perm[[k, p]] = perm[[p, k]]

        x = A[k:, k].copy()
        norm_x = np.linalg.norm(x)
        alpha = -norm_x if x[0] >= 0 else norm_x
        v = x
        v[0] -= alpha
        nv = np.linalg.norm(v)
        if nv > _EPS:
            v /= nv
            A[k:, k:] -= 2.0 * np.outer(v, v @ A[k:, k:])
            U[:, k:] -= 2.0 * np.outer(U[:, k:] @ v, v)
        rank += 1

    # Permutation matrix: A @ P = A_perm, column j of A_perm is column perm[j] of A.
    P = np.zeros((n, n))
    P[perm, np.arange(n)] = 1.0

    R = np.zeros((m, n))
    if rank == 0:
        return U, R, P

    R1 = np.triu(A[:rank, :])  # rank x n

    # R1^T = Z T  ->  R1 = T^T Z^T, with T^T = [T1^T, 0].
    Z, T = householder_reflection(R1.T)  # Z: n x n, T: n x rank
    R[:rank, :rank] = T[:rank, :rank].T

    V = P @ Z
    return U, R, V
