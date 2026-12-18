"""Program entry point for the Command Line Board Game Battle and Data Statistics System."""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from app.lobby import Lobby  # noqa: E402

STORAGE_DIR = os.path.join(_HERE, "storage")


def main():
    os.makedirs(STORAGE_DIR, exist_ok=True)
    lobby = Lobby(
        os.path.join(STORAGE_DIR, "board_game.db"),
        os.path.join(STORAGE_DIR, "config.json"),
    )
    lobby.run()


if __name__ == "__main__":
    main()
