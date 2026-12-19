"""Program entry point.

Run from the project root with:
    python -m src.main
"""
import argparse

from .cli import run


def parse_args():
    parser = argparse.ArgumentParser(description="命令行数据预处理与分析工具")
    parser.add_argument(
        "--output",
        default="outputs",
        help="结果与历史记录的输出目录（默认：outputs）",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    run(args.output)


if __name__ == "__main__":
    main()
