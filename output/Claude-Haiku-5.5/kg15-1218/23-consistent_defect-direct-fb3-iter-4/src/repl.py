"""Interactive read-eval-print loop for PyCombinator."""

import argparse

try:  # Enable line editing and history when available.
    import readline  # noqa: F401
except ImportError:
    pass

from src.expr import global_env
from src.reader import read


class REPL:
    """The interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only = read_only
        self.env = global_env.copy()

    def evaluate(self, line):
        """Process one line of input and return the text to display."""
        try:
            expr = read(line)
            if self.read_only:
                return repr(expr)
            value = expr.eval(self.env)
            if value is None:
                return "错误：表达式求值失败，存在未定义的名称。"
            return str(value)
        except SyntaxError as e:
            return f"语法错误：{e}"
        except TypeError as e:
            return f"类型错误：{e}"
        except KeyboardInterrupt:
            return "解析已中断。"
        except Exception as e:  # noqa: BLE001 - report any runtime failure
            return f"运行错误：{e}"

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D at the prompt exits."""
        mode = "（只读调试模式）" if self.read_only else ""
        print(f"PyCombinator 解释器{mode}。输入表达式后回车执行，Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break
            if not line.strip():
                continue
            if line.strip() in ("exit", "quit"):
                print("再见！")
                break
            try:
                output = self.evaluate(line)
            except KeyboardInterrupt:
                output = "已中断。"
            print(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 交互式解释器")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读调试模式：显示表达式解析后的 Python repr 表示，不执行求值",
    )
    args = parser.parse_args(argv)
    REPL(read_only=args.read).run()


if __name__ == "__main__":
    main()
