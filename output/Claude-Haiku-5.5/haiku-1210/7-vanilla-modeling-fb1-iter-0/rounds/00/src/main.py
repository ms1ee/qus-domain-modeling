"""Entry point: Command Line Board Game Battle and Data Statistics System."""

from data.database import DatabaseManager
from game.lobby import GameLobby
from utils.config import DEFAULT_CONFIG_PATH, ConfigManager

DB_PATH = "board_game.db"


def main():
    config = ConfigManager()
    config.load(DEFAULT_CONFIG_PATH)
    db = DatabaseManager(DB_PATH)
    try:
        GameLobby(db, config).start()
    except KeyboardInterrupt:
        print("\n系统已中断退出。")
    except SystemExit as exc:
        if exc.code:
            print(exc.code)
    finally:
        config.save(DEFAULT_CONFIG_PATH)
        db.close()


if __name__ == "__main__":
    main()
