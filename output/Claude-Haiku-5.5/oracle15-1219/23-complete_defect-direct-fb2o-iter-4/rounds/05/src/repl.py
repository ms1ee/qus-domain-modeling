"""Interactive read-eval-print loop for PyCombinator."""

import argparse
import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import evaluate_checked, global_env
from src.reader import read


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.read_only = read_only
        self.env = global_env.copy()

    def _parse(self, line):
        # Parsing status goes to stderr only when it is an interactive terminal,
        # so that result output on stdout stays clean.
        show_status = sys.stderr.isatty()
        if show_status:
            sys.stderr.write("正在解析...\r")
            sys.stderr.flush()
        try:
            return read(line)
        finally:
            if show_status:
                sys.stderr.write(" " * 16 + "\r")
                sys.stderr.flush()

    def process_line(self, line):
        """Parse and (unless read-only) evaluate one line; return the output text."""
        try:
            expr = self._parse(line)
        except SyntaxError as e:
            return f"错误: 语法错误 (SyntaxError): {e}"
        except Exception as e:
            return f"错误: 语法错误 ({type(e).__name__}): {e}"
        if self.read_only:
            return repr(expr)
        try:
            value = evaluate_checked(expr, self.env)
        except NameError as e:
            return f"错误: 名称错误 (NameError): {e}"
        except TypeError as e:
            return f"错误: 类型错误 (TypeError): {e}"
        except ZeroDivisionError as e:
            return f"错误: 数学错误 (ZeroDivisionError): {e}"
        except RecursionError:
            return "错误: 运行错误 (RecursionError): 递归深度超出限制"
        except Exception as e:
            return f"错误: 运行错误 ({type(e).__name__}): {e}"
        return str(value)

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        mode = "读取模式" if self.read_only else "求值模式"
        print(f"PyCombinator 解释器 ({mode})。按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                output = self.process_line(line)
            except KeyboardInterrupt:
                sys.stdout.write("\n已中断当前输入\n")
                sys.stdout.flush()
                continue
            print(output)
            sys.stdout.flush()


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 交互式解释器")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读模式：解析表达式并显示其 repr 表示，不执行求值",
    )
    args = parser.parse_args(argv)
    REPL(read_only=args.read).run()


if __name__ == "__main__":
    main()
