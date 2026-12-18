"""Matrix decomposition algorithms.

ALGORITHMS maps each algorithm name to a tuple (function, factor_labels).
To add a new algorithm, implement it in a new module and register it here;
existing command-line interfaces remain unchanged.
"""

from .LU import LU_factorization
from .Gram_Schmidt import gram_schmidt
from .HouseHold import householder_reflection
from .Givens import givens_rotation
from .URV import URV_factorization

ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}

__all__ = [
    "ALGORITHMS",
    "LU_factorization",
    "gram_schmidt",
    "householder_reflection",
    "givens_rotation",
    "URV_factorization",
]
