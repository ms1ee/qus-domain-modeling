import sys

from src.expr import evaluate, global_env
from src.reader import read

WELCOME = "PyCombinator 解释器 - 输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。"
READ_WELCOME = "PyCombinator 只读调试模式 - 输入表达式后显示其 Python 表示 (repr)，按 Ctrl-D 或 Ctrl-C 退出。"
USAGE = "用法: python -m src.repl [--read]"
MODES = ("normal", "read")


def _enable_line_editing():
    """Enable history and command-line editing when readline is available."""
    try:
        import readline  # noqa: F401
    except ImportError:
        pass


class REPL:
    def __init__(self, prompt="> ", mode="normal", historyEnabled=True):
        if mode not in MODES:
            raise ValueError(f"未知模式: {mode}")
        self.prompt = prompt
        self.mode = mode
        self.historyEnabled = historyEnabled
        self.env = global_env.copy()
        if self.historyEnabled:
            _enable_line_editing()

    def handle_line(self, line):
        """Parse and (in normal mode) evaluate one line, printing the outcome."""
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return

        if self.mode == "read":
            print(repr(expr))
            return

        try:
            value = evaluate(expr, self.env)
        except NameError as e:
            print(f"名称错误: {e}")
        except TypeError as e:
            print(f"类型错误: {e}")
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
        except Exception as e:  # ArithmeticError, ValueError, etc.
            print(f"运行时错误: {type(e).__name__}: {e}")
        else:
            print(value)

    def run(self):
        print(READ_WELCOME if self.mode == "read" else WELCOME)
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break
            if not line.strip():
                continue
            try:
                self.handle_line(line)
            except KeyboardInterrupt:
                print("\n解析已被用户中断。")


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    mode = "normal"
    for arg in args:
        if arg == "--read":
            mode = "read"
        else:
            print(f"无效参数: {arg}")
            print(USAGE)
            sys.exit(2)
    REPL(mode=mode).run()


if __name__ == "__main__":
    main()
