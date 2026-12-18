"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.reader import read
from src.expr import global_env, Value


class REPL:
    """Command-line interactive environment.

    Constructing the object does not start the loop; call start().
    Set mode to 'read' to only display the repr of parsed expressions.
    """

    def __init__(self):
        self.prompt = '> '
        self.mode = 'normal'
        self.history = []
        self.env = global_env.copy()

    def is_read_only(self):
        return self.mode == 'read'

    def evaluate_line(self, line):
        """Process one line of input and return the text to display.

        Returns None for blank input.
        """
        text = line.strip()
        if not text:
            return None
        self.history.append(text)
        try:
            expr = read(text)
        except SyntaxError as e:
            return f"语法错误: {e}"
        except KeyboardInterrupt:
            return "已中断解析"

        if self.is_read_only():
            return repr(expr)

        try:
            value = expr.eval(self.env)
        except TypeError as e:
            return f"类型错误: {e}"
        except KeyboardInterrupt:
            return "已中断求值"
        except Exception as e:
            return f"运行时错误: {type(e).__name__}: {e}"

        if value is None:
            return "运行时错误: 表达式中存在未定义的名称"
        if isinstance(value, Value):
            return str(value)
        return str(value)

    def start(self):
        try:
            import readline  # noqa: F401  (enables history and line editing)
        except ImportError:
            pass

        mode_text = "只读调试模式" if self.is_read_only() else "交互模式"
        print(f"PyCombinator 解释器 ({mode_text})")
        print("输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")

        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                output = self.evaluate_line(line)
            except KeyboardInterrupt:
                output = "已中断"
            if output is not None:
                print(output)
        print("再见！")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = False
    for arg in argv:
        if arg == '--read':
            read_only = True
        else:
            print(f"未知参数: {arg}")
            print("用法: python -m src.repl [--read]")
            return 2
    repl = REPL()
    if read_only:
        repl.mode = 'read'
    repl.start()
    return 0


if __name__ == '__main__':
    sys.exit(main())
