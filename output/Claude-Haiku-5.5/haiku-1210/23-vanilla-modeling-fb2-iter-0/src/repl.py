"""Interactive read-eval-print loop for PyCombinator."""
import sys

from src.reader import read
from src.expr import global_env

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    readline = None


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only = read_only
        self.history_enabled = readline is not None
        self.env = global_env.copy()

    def process_line(self, line):
        """Process one line of input and return the text to display (or None)."""
        text = line.strip()
        if not text:
            return None
        try:
            expr = read(text)
        except SyntaxError as e:
            return f"语法错误: {e}"
        if self.read_only:
            return repr(expr)
        try:
            result = expr.eval(self.env)
        except TypeError as e:
            return f"类型错误: {e}"
        except ZeroDivisionError as e:
            return f"数学错误: {e}"
        except Exception as e:  # noqa: BLE001
            return f"求值错误: {e}"
        if result is None:
            return "求值错误: 表达式中存在未定义的名称"
        return str(result)

    def run(self):
        """Run the interactive loop until Ctrl-D or Ctrl-C."""
        if self.read_only:
            print("PyCombinator 只读调试模式 (输入 Ctrl-D 或 Ctrl-C 退出)")
        else:
            print("PyCombinator 解释器 (输入 Ctrl-D 或 Ctrl-C 退出)")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                output = self.process_line(line)
            except KeyboardInterrupt:
                print("\n解析已中断")
                continue
            if output is not None:
                print(output)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = False
    for arg in argv:
        if arg == "--read":
            read_only = True
        else:
            print(f"无效参数: {arg}，可用参数: --read")
            return 2
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
