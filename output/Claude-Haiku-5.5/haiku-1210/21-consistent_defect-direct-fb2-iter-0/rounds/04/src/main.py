import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.console_app import ConsoleApp


def main():
    app = ConsoleApp()
    app.run()


if __name__ == "__main__":
    main()
