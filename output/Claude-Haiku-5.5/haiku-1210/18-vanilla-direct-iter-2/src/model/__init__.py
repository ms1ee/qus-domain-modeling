"""Matrix decomposition algorithms and their registry.

To add a new algorithm, implement it in a new module here and register it
in DECOMPOSITIONS. Existing invocation interfaces are unaffected.
"""

from .LU import LU_factorization
from .Gram_Schmidt import gram_schmidt
from .HouseHold import householder_reflection
from .Givens import givens_rotation
from .URV import URV_factorization

# name -> (function, output labels in return order)
DECOMPOSITIONS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}

MODEL_NAMES = tuple(DECOMPOSITIONS.keys())

__all__ = [
    "LU_factorization",
    "gram_schmidt",
    "householder_reflection",
    "givens_rotation",
    "URV_factorization",
    "DECOMPOSITIONS",
    "MODEL_NAMES",
]
