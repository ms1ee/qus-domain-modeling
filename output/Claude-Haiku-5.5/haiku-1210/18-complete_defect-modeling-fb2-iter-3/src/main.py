import sys

from cli import CommandLineInterface


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    return CommandLineInterface().run(list(argv))


if __name__ == "__main__":
    sys.exit(main())
