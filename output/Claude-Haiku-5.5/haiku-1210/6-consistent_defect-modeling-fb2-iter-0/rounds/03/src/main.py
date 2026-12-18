"""程序入口：启动命令行数据预处理与分析工具。"""
from cli import CommandLineApp


def main():
    app = CommandLineApp()
    app.run()


if __name__ == "__main__":
    main()
