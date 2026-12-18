import sys

from src.expr import evaluate, global_env
from src.reader import read


def _setup_history():
    """Enable line editing and history if the readline module is available."""
    try:
        import readline  # noqa: F401
    except ImportError:
        pass


class REPL:
    """Interactive read-eval-print loop for PyCombinator."""

    def __init__(self, read_mode=False):
        self.prompt = "> "
        self.read_mode = read_mode
        self.env = global_env.copy()

    def process_line(self, line):
        """Parse and (unless in read-only mode) evaluate one line; return the output text."""
        expr = read(line)
        if self.read_mode:
            return repr(expr)
        value = evaluate(expr, self.env)
        return str(value)

    def run(self):
        _setup_history()
        print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)")
        if self.read_mode:
            print("只读调试模式：将显示表达式的 Python repr 表示")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                print(self.process_line(line))
            except KeyboardInterrupt:
                print("\n输入已取消")
            except SyntaxError as e:
                print(f"语法错误：{e}")
            except NameError as e:
                print(f"名称错误：{e}")
            except TypeError as e:
                print(f"类型错误：{e}")
            except RecursionError:
                print("运行时错误：递归深度超过限制")
            except Exception as e:
                print(f"运行时错误：{type(e).__name__}: {e}")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_mode = "--read" in argv
    REPL(read_mode=read_mode).run()


if __name__ == "__main__":
    main()
