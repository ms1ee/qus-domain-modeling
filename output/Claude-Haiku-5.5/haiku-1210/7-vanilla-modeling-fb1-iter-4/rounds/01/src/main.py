"""Application entry point for the command line board game system."""
from ui.lobby import Lobby


DB_PATH = "board_game.db"
CONFIG_PATH = "system_config.json"
EXPORT_DIR = "exports"


def main():
    lobby = Lobby(db_path=DB_PATH, config_path=CONFIG_PATH, export_dir=EXPORT_DIR)
    lobby.run()


if __name__ == "__main__":
    main()
