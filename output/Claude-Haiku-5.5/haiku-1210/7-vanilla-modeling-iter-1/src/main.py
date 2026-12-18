"""Entry point of the board game battle and data statistics system."""
from cli.app import App


def main():
    app = App()
    app.run()


if __name__ == "__main__":
    main()
