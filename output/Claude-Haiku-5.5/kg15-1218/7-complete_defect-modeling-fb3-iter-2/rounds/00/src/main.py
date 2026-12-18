"""Program entry point for the board game battle and data statistics system."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from app import GameApp  # noqa: E402

RUNTIME_DIR = os.path.join(os.path.dirname(SRC_DIR), "runtime")


def main():
    os.makedirs(RUNTIME_DIR, exist_ok=True)
    db_path = os.path.join(RUNTIME_DIR, "battles.db")
    config_path = os.path.join(RUNTIME_DIR, "config.json")
    app = GameApp(db_path, config_path)
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已中断，数据已保存。")


if __name__ == "__main__":
    main()
