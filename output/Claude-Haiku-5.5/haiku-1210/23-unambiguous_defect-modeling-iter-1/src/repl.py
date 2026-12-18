"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.reader import read
from src.expr import global_env, Value

_FLAGS_READ = ("--read", "-r")
_FLAGS_DEBUG = ("--debug", "-d")


class REPL:
    """Command-line interactive environment."""

    def __init__(self, read_only=False, debug=False, prompt="PyCombinator> "):
        self.prompt = prompt
        self.read_only = read_only
        self.debug = debug
        self.history_enabled = False

    def _setup_history(self):
        try:
            import readline  # noqa: F401  (enables history and line editing)
            self.history_enabled = True
        except ImportError:
            self.history_enabled = False

    def _banner(self):
        if self.read_only:
            return "PyCombinator 解析调试模式 (只读): 输入表达式查看其 repr。Ctrl-D 或 Ctrl-C 退出。"
        return "PyCombinator 解释器: 输入表达式即可求值。Ctrl-D 或 Ctrl-C 退出。"

    def run(self):
        """Start the interactive loop."""
        self._setup_history()
        print(self._banner())
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                self.handle_line(line)
            except KeyboardInterrupt:
                print()
                break
        print("再见！")

    def handle_line(self, line):
        """Parse and (unless in read-only mode) evaluate one line, printing results."""
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return

        if self.read_only or self.debug:
            print(repr(expr))
        if self.read_only:
            return

        try:
            value = expr.eval(global_env.copy())
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except NameError as e:
            print(f"名称错误: {e}")
            return
        except ZeroDivisionError as e:
            print(f"除零错误: {e}")
            return
        except RecursionError:
            print("递归错误: 递归深度超出限制")
            return
        except Exception as e:
            print(f"运行时错误: {e}")
            return

        if value is None:
            print("名称错误: 未定义的名称")
        else:
            print(self.format_value(value))

    def format_value(self, value):
        if isinstance(value, Value):
            return str(value)
        return repr(value)


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    known = _FLAGS_READ + _FLAGS_DEBUG
    unknown = [a for a in args if a not in known]
    if unknown:
        print(f"无法识别的参数: {' '.join(unknown)}", file=sys.stderr)
        return 2
    read_only = any(a in _FLAGS_READ for a in args)
    debug = any(a in _FLAGS_DEBUG for a in args)
    REPL(read_only=read_only, debug=debug).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
