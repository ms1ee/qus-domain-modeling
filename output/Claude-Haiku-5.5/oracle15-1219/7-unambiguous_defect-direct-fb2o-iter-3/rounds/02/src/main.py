"""Entry point of the Board Game Battle & Data Statistics System.

Run with:  python src/main.py
"""
from data.database import DatabaseManager
from ui.lobby import Lobby
from utils.config import ConfigManager


def main():
    db = DatabaseManager()
    config = ConfigManager()
    try:
        Lobby(db, config).run()
    except KeyboardInterrupt:
        print("\n系统已中断，未完成的对局已保存。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
