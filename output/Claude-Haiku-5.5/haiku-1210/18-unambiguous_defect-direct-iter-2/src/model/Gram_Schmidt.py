"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition A = Q @ R.

    Parameters
    ----------
    A : array_like, matrix (m x n)

    Returns
    -------
    (Q, R) : Q is m x n with orthonormal columns (zero columns for
             linearly dependent input), R is n x n upper triangular.
    """
    V = np.array(A, dtype=float, copy=True)
    if V.ndim != 2:
        raise ValueError("gram_schmidt requires a 2-D matrix")

    m, n = V.shape
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    tol = 1e-12 * max(1.0, float(np.linalg.norm(V)))

    for j in range(n):
        norm_vj = float(np.linalg.norm(V[:, j]))
        R[j, j] = norm_vj
        if norm_vj > tol:
            Q[:, j] = V[:, j] / norm_vj
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0
        # Remove the q_j component from the remaining columns (modified GS).
        for k in range(j + 1, n):
            R[j, k] = float(Q[:, j] @ V[:, k])
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
