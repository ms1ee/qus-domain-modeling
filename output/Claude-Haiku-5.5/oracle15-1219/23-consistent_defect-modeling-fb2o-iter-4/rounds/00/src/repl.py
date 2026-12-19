"""Interactive read-eval-print loop for PyCombinator."""

import argparse

from src.expr import Name, global_env
from src.reader import read

BANNER = (
    "PyCombinator 解释器\n"
    "输入表达式后按回车执行，Ctrl-D 或 Ctrl-C 退出。"
)


def _enable_line_editing():
    """Enable history and line editing if the readline module is available."""
    try:
        import readline  # noqa: F401
    except ImportError:
        pass


def _format_syntax_error(err):
    reason = err.args[0] if err.args else str(err)
    column = getattr(err, "offset", None)
    if column:
        return f"语法错误（第 {column} 列）：{reason}"
    return f"语法错误：{reason}"


def _format_runtime_error(err):
    if isinstance(err, NameError):
        return f"未定义的名称：{err}"
    if isinstance(err, TypeError):
        return f"类型错误：{err}"
    if isinstance(err, ZeroDivisionError):
        return f"除零错误：{err}"
    return f"运行时错误：{type(err).__name__}: {err}"


class REPL:
    """Read-eval-print loop. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only_mode = read_only
        self.history = []
        self.env = global_env.copy()

    def process(self, line):
        """Parse and (unless in read-only mode) evaluate one line.

        Returns the text to display.
        """
        try:
            expr = read(line)
        except SyntaxError as err:
            return _format_syntax_error(err)

        if self.read_only_mode:
            return repr(expr)

        try:
            value = expr.eval(self.env)
        except Exception as err:  # reported to the user, REPL keeps running
            return _format_runtime_error(err)

        if value is None:
            if isinstance(expr, Name):
                return f"未定义的名称：'{expr.string}'"
            return "错误：未定义的名称"
        return str(value)

    def run(self):
        """Start the interactive loop until Ctrl-D or Ctrl-C."""
        _enable_line_editing()
        print(BANNER)
        if self.read_only_mode:
            print("（只读模式：显示表达式的 Python 表示）")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            line = line.strip()
            if not line:
                continue
            self.history.append(line)
            try:
                output = self.process(line)
            except KeyboardInterrupt:
                output = "已中断解析/执行"
            print(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 交互式环境")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读调试模式：显示表达式的 repr 表示",
    )
    args = parser.parse_args(argv)
    REPL(read_only=args.read).run()


if __name__ == "__main__":
    main()
