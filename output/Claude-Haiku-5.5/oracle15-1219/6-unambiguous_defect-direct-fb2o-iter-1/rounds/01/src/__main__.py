"""支持通过 ``python -m src`` 启动程序。"""
from .cli import CLI


def main():
    CLI().run()


if __name__ == "__main__":
    main()
