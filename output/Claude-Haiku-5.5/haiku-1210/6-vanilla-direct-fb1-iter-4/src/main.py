"""Program entry point: python -m src.main"""
from src.cli import run_main_menu
from src.state import AppState


def main() -> None:
    try:
        run_main_menu(AppState())
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
