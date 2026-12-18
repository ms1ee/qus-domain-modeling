"""程序入口：在项目根目录执行 `python -m src.main` 启动命令行工具。"""

from .cli import run_app


def main():
    run_app()


if __name__ == "__main__":
    main()
