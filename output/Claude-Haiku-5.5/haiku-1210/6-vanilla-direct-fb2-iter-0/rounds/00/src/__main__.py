"""程序入口：在项目根目录执行 `python -m src` 启动命令行工具。"""
from src.cli import App


def main() -> None:
    App().run()


if __name__ == "__main__":
    main()
