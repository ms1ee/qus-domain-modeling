"""Entry point of the Command Line Board Game Battle and Data Statistics System."""
from data.database import DatabaseManager
from ui.menu import MainMenu
from utils.config import ConfigManager

DB_PATH = "battle_data.db"


def main():
    config = ConfigManager()
    db = DatabaseManager(DB_PATH)
    try:
        MainMenu(db, config).run()
    except (KeyboardInterrupt, EOFError):
        print("\n检测到中断，已保存当前状态。")
        config.save()
    finally:
        db.close()


if __name__ == "__main__":
    main()
