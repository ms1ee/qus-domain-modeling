"""程序入口：启动命令行数据预处理与分析工具。

用法：python src/main.py [--output-dir 输出目录]
"""
import argparse
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli import CommandLineInterface  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="命令行数据预处理与分析工具")
    parser.add_argument("--output-dir", default=None,
                        help="结果输出目录（默认：当前目录下的 output）")
    args = parser.parse_args()
    CommandLineInterface(output_dir=args.output_dir).run()


if __name__ == "__main__":
    main()
