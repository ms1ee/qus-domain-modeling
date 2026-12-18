"""程序入口。运行方式（项目根目录下）：python -m src.main"""
from .cli import App


def main():
    try:
        App().run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
