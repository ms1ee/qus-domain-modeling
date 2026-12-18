"""Interactive read-eval-print loop for PyCombinator."""

import argparse

from src.reader import read
from src.expr import global_env, Number


class REPL:
    """Command-line interactive environment."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.read_only_mode = read_only
        self.history_enabled = False
        self.env = global_env.copy()
        self._setup_history()

    def _setup_history(self):
        try:
            import readline  # noqa: F401  (enables history and line editing)
            self.history_enabled = True
        except ImportError:
            self.history_enabled = False

    def process(self, line):
        """Process one line of input and return the text to display."""
        try:
            expr = read(line)
        except SyntaxError as e:
            return "语法错误: {}".format(e)

        if self.read_only_mode:
            return repr(expr)

        try:
            value = expr.eval(self.env)
        except TypeError as e:
            return "类型错误: {}".format(e)
        except ZeroDivisionError:
            return "数学错误: 除数不能为零"
        except RecursionError:
            return "运行错误: 递归深度超出限制"
        except Exception as e:
            return "运行时错误: {}".format(e)

        if value is None:
            return "求值失败: 存在未定义的变量或无效的表达式"
        if isinstance(value, Number):
            return str(value)
        return str(value)

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        print("欢迎使用 PyCombinator 解释器。输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")
        if self.read_only_mode:
            print("当前为只读调试模式：将显示表达式的 Python 表示形式（repr）。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                output = self.process(line)
            except KeyboardInterrupt:
                print("\n已中断当前查询")
                continue
            print(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 交互式解释器")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读调试模式：显示表达式的 Python 表示形式而不执行",
    )
    args = parser.parse_args(argv)
    REPL(read_only=args.read).run()


if __name__ == "__main__":
    main()
