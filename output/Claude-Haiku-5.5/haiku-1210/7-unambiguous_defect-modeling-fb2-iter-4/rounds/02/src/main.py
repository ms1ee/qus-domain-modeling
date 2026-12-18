"""Entry point of the board game battle and data statistics system."""
from app import GameApp


def main():
    app = GameApp()
    try:
        app.run()
    finally:
        app.close()


if __name__ == "__main__":
    main()
