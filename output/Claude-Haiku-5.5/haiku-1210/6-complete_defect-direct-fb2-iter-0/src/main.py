"""程序入口：支持 ``python -m src.main`` 启动。"""
from .cli import run_app


def main() -> None:
    run_app()


if __name__ == "__main__":
    main()
