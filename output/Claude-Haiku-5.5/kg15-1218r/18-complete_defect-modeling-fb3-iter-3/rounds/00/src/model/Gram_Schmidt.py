"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


_TOLERANCE = 1e-12


def gram_schmidt(A):
    """Return (Q, R) such that A = Q @ R.

    Args:
        A: array-like matrix of shape (m, n) with m >= n and linearly
           independent columns.

    Returns:
        Q: numpy array of shape (m, n) with orthonormal columns.
        R: upper triangular numpy array of shape (n, n).
    """
    V = np.array(A, dtype=float, copy=True)
    if V.ndim != 2:
        raise ValueError("Gram-Schmidt requires a two-dimensional matrix.")
    m, n = V.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns.")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    for j in range(n):
        norm = np.linalg.norm(V[:, j])
        if norm < _TOLERANCE:
            raise ValueError(
                "Columns are linearly dependent; Gram-Schmidt QR cannot proceed."
            )
        R[j, j] = norm
        Q[:, j] = V[:, j] / norm
        if j + 1 < n:
            R[j, j + 1:] = Q[:, j] @ V[:, j + 1:]
            V[:, j + 1:] -= np.outer(Q[:, j], R[j, j + 1:])
    return Q, R
