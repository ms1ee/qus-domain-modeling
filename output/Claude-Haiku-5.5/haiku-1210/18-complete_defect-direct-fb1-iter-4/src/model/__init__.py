from .LU import LU_factorization
from .Gram_Schmidt import gram_schmidt
from .HouseHold import householder_reflection
from .Givens import givens_rotation
from .URV import URV_factorization

# Registry of decomposition algorithms: model name -> function.
# Adding a new algorithm only requires registering it here.
ALGORITHMS = {
    "LU": LU_factorization,
    "QR": gram_schmidt,
    "HR": householder_reflection,
    "GR": givens_rotation,
    "URV": URV_factorization,
}

# Names of returned matrices for each model, in return order.
OUTPUT_NAMES = {
    "LU": ("L", "U", "P"),
    "QR": ("Q", "R"),
    "HR": ("Q", "R"),
    "GR": ("Q", "R"),
    "URV": ("U", "R", "V"),
}

__all__ = [
    "LU_factorization",
    "gram_schmidt",
    "householder_reflection",
    "givens_rotation",
    "URV_factorization",
    "ALGORITHMS",
    "OUTPUT_NAMES",
]
