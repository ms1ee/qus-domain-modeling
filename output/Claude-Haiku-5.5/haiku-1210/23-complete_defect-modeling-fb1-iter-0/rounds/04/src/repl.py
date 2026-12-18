"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  enables line editing and history when available
except ImportError:
    pass

from src.reader import read_complete
from src.expr import global_env

PROMPT = "PyCombinator> "
MODE_EVAL = "eval"
MODE_READ = "read"

USAGE = """用法: python -m src.repl [--read]
  (无参数)  进入交互式求值环境
  --read    只读调试模式：显示表达式解析后的 Python repr
"""


class REPL:
    """Interactive environment for PyCombinator."""

    def __init__(self, mode: str = MODE_EVAL):
        self.mode = mode
        self.history = []
        self.prompt = PROMPT

    def handle(self, line):
        """Process one line of input and return the text to display."""
        try:
            expr = read_complete(line)
        except SyntaxError as e:
            return f"语法错误: {e}"

        if self.mode == MODE_READ:
            return repr(expr)

        try:
            value = expr.eval(global_env.copy())
        except TypeError as e:
            return f"类型错误: {e}"
        except RecursionError:
            return "运行时错误: 递归深度超出限制"
        except ZeroDivisionError:
            return "数学错误: 除数不能为零"
        except Exception as e:
            return f"运行时错误: {e}"

        if value is None:
            return "错误: 表达式包含未定义的名称"
        return str(value)

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        mode_name = "只读解析模式" if self.mode == MODE_READ else "求值模式"
        print(f"PyCombinator 解释器 ({mode_name})。按 Ctrl-D 或 Ctrl-C 退出。")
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
                output = self.handle(line)
            except KeyboardInterrupt:
                print("\n已中断当前输入。")
                continue
            print(output)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    mode = MODE_EVAL
    for arg in args:
        if arg == "--read":
            mode = MODE_READ
        elif arg in ("-h", "--help"):
            print(USAGE)
            return 0
        else:
            print(f"未知参数: {arg}")
            print(USAGE)
            return 2
    REPL(mode).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
