import sys

from cli import CommandLineInterface


def main(argv=None):
    """Entry point: python main.py [--model ALGORITHM] [--input FILE_PATH]"""
    cli = CommandLineInterface()
    return cli.run(argv)


if __name__ == "__main__":
    sys.exit(main())
