"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  Decomposition algorithm: LU, QR, HR, GR or URV
    --input  Path to a TXT matrix file (defaults to the configured data path)
"""

import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, get_default_data_path, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


PROGRAM_DESCRIPTION = "Matrix decomposition toolkit (LU, QR, HR, GR, URV)."


def _run_lu(A):
    L, U, P = LU_factorization(A)
    return [
        ("L", "unit lower triangular factor", L),
        ("U", "upper triangular factor", U),
        ("P", "permutation matrix, P @ A = L @ U", P),
    ]


def _run_qr(A):
    Q, R = gram_schmidt(A)
    return [
        ("Q", "orthonormal columns (Gram-Schmidt)", Q),
        ("R", "upper triangular factor", R),
    ]


def _run_hr(A):
    Q, R = householder_reflection(A)
    return [
        ("Q", "orthogonal matrix (Householder)", Q),
        ("R", "upper triangular factor", R),
    ]


def _run_gr(A):
    Q, R = givens_rotation(A)
    return [
        ("Q", "orthogonal matrix (Givens)", Q),
        ("R", "upper triangular factor", R),
    ]


def _run_urv(A):
    U, R, V = URV_factorization(A)
    return [
        ("U", "orthogonal matrix", U),
        ("R", "lower triangular middle factor", R),
        ("V", "orthogonal matrix, A = U @ R @ V.T", V),
    ]


# Registry of algorithms. Adding a new algorithm only requires a new entry here.
ALGORITHMS = {
    "LU": _run_lu,
    "QR": _run_qr,
    "HR": _run_hr,
    "GR": _run_gr,
    "URV": _run_urv,
}


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description=PROGRAM_DESCRIPTION,
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=sorted(ALGORITHMS.keys()),
        default=None,
        help="decomposition algorithm (LU, QR, HR, GR, URV)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix data file (default: configured data path)",
    )
    return parser


def _print_usage(parser, stream=sys.stderr):
    stream.write(parser.format_usage())
    stream.write("Use -h or --help for full instructions.\n")


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        _print_usage(parser)
        print("Error: --model is required. Choose one of: "
              + ", ".join(sorted(ALGORITHMS.keys())), file=sys.stderr)
        return 1

    if args.model not in SUPPORTED_MODELS or args.model not in ALGORITHMS:
        _print_usage(parser)
        print("Error: unsupported model '%s'." % args.model, file=sys.stderr)
        return 1

    path = args.input if args.input is not None else get_default_data_path()

    try:
        A = load_array(path, args.model)
    except FileNotFoundError:
        print("Error: input file not found: %s" % path, file=sys.stderr)
        return 1
    except IsADirectoryError:
        print("Error: input path is a directory, not a file: %s" % path,
              file=sys.stderr)
        return 1
    except PermissionError:
        print("Error: permission denied when reading: %s" % path,
              file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print("Error: input file is not a readable text file: %s" % path,
              file=sys.stderr)
        return 1
    except OSError as exc:
        print("Error: cannot read input file %s: %s" % (path, exc),
              file=sys.stderr)
        return 1
    except ValueError as exc:
        print("Error: invalid matrix data in %s: %s" % (path, exc),
              file=sys.stderr)
        return 1

    try:
        results = ALGORITHMS[args.model](A)
    except ValueError as exc:
        print("Error: cannot compute %s decomposition: %s" % (args.model, exc),
              file=sys.stderr)
        return 1

    print("Input file: %s" % path)
    print("Model: %s" % args.model)
    print("")
    print("Matrix A (%d x %d):" % A.shape)
    print_array(A)
    print("")

    for name, description, matrix in results:
        print("%s (%s), shape %d x %d:" % (name, description,
                                          matrix.shape[0], matrix.shape[1]))
        print_array(matrix)
        print("")

    print("Rank of A: %d" % rank_of_matrix(A))
    return 0


if __name__ == "__main__":
    sys.exit(main())
