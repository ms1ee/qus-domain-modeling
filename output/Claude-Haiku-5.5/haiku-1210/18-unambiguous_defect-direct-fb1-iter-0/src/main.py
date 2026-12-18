import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, get_default_data_path, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


USAGE = "Usage: python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]"


class _UsageParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(f"Error: {message}\n{USAGE}\n")
        sys.exit(2)


def build_parser():
    parser = _UsageParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(SUPPORTED_MODELS),
        default=None,
        help="decomposition algorithm: LU, QR, HR, GR or URV",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        help="path to the matrix data file (TXT); defaults to the built-in data file",
    )
    return parser


def _run_lu(A):
    L, U, P = LU_factorization(A)
    return [("L (lower triangular)", L), ("U (upper triangular)", U), ("P (permutation)", P)]


def _run_qr(A):
    Q, R = gram_schmidt(A)
    return [("Q (orthonormal columns)", Q), ("R (upper triangular)", R)]


def _run_hr(A):
    Q, R = householder_reflection(A)
    return [("Q (orthogonal)", Q), ("R (upper triangular)", R)]


def _run_gr(A):
    Q, R = givens_rotation(A)
    return [("Q (orthogonal)", Q), ("R (upper triangular)", R)]


def _run_urv(A):
    U, R, V = URV_factorization(A)
    return [("U (orthonormal columns)", U), ("R (upper triangular)", R), ("V (orthogonal)", V)]


# Algorithm registry: adding a new algorithm only requires a new entry here.
ALGORITHMS = {
    "LU": _run_lu,
    "QR": _run_qr,
    "HR": _run_hr,
    "GR": _run_gr,
    "URV": _run_urv,
}


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        print(USAGE)
        print("Error: --model is required. Supported algorithms: LU, QR, HR, GR, URV")
        return 1

    input_path = args.input if args.input else get_default_data_path()

    try:
        A = load_array(input_path, args.model)
    except (ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        results = ALGORITHMS[args.model](A)
    except (ValueError, ArithmeticError) as exc:
        print(f"Error: decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {args.model}")
    print(f"Input file: {input_path}")
    print(f"Matrix A ({A.shape[0]}x{A.shape[1]}):")
    print_array(A)
    print()
    for title, M in results:
        print(f"{title}:")
        print_array(M)
        print()
    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
