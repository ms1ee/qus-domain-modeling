"""Interactive read-eval-print loop for PyCombinator."""
import sys

from src.expr import LambdaFunction, Number, PrimitiveFunction, eval_expr, global_env
from src.reader import read


def _enable_history():
    """Enable line editing and history if the readline module is available."""
    try:
        import readline  # noqa: F401
        return True
    except ImportError:
        return False


class REPL:
    """Interactive environment for PyCombinator."""

    def __init__(self, read_only=False):
        self.prompt = '> '
        self.read_only_mode = read_only
        self.history_enabled = _enable_history()
        self.env = global_env.copy()
        self.is_parsing = False

    @staticmethod
    def format_value(value):
        if isinstance(value, Number):
            return str(value)
        if isinstance(value, (LambdaFunction, PrimitiveFunction)):
            return str(value)
        return repr(value)

    def process_line(self, line):
        """Parse and (unless in read-only mode) evaluate one line; return output text."""
        self.is_parsing = True
        try:
            expr = read(line)
        finally:
            self.is_parsing = False
        if self.read_only_mode:
            return repr(expr)
        value = eval_expr(expr, self.env)
        return self.format_value(value)

    def run(self):
        print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)")
        if self.read_only_mode:
            print("只读调试模式：仅显示表达式的 Python 表示")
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
                print("\n已中断")
            except SyntaxError as exc:
                print(f"语法错误: {exc}")
            except NameError as exc:
                print(f"名称错误: {exc}")
            except TypeError as exc:
                print(f"类型错误: {exc}")
            except ZeroDivisionError:
                print("数学错误: 除数不能为零")
            except RecursionError:
                print("递归深度超出限制")
            except Exception as exc:
                print(f"运行时错误: {exc}")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = '--read' in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
