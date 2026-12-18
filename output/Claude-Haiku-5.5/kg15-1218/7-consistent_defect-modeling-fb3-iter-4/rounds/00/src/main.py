"""Application entry point for the board game battle and statistics system."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from ui.cli import LobbyApp  # noqa: E402

DEFAULT_DB_PATH = os.path.join(PROJECT_ROOT, "battle_records.db")


def main():
    db = DatabaseManager(DEFAULT_DB_PATH)
    try:
        LobbyApp(db).run()
    except (KeyboardInterrupt, EOFError):
        print("\n检测到异常退出：未完成对局已保存，下次可通过「继续对局」恢复。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
