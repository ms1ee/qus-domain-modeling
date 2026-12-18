"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:  # Enables history and line editing where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover
    pass

from .reader import read
from .expr import global_env, Name


class REPL:
    """Command-line interactive environment."""

    def __init__(self, read_mode=False):
        self.prompt = '> '
        self.read_mode = read_mode

    def run(self):
        """Start the interactive loop until Ctrl-D or Ctrl-C at the prompt."""
        mode_text = "（只读调试模式）" if self.read_mode else ""
        print(f"PyCombinator 解释器{mode_text}  (按 Ctrl-D 或 Ctrl-C 退出)")
        env = global_env.copy()
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                self.handle_line(line, env)
            except KeyboardInterrupt:
                print("\n错误: 已中断当前输入")

    def handle_line(self, line, env):
        """Parse and (unless in read mode) evaluate one line, printing the result."""
        try:
            expr = read(line)
        except SyntaxError as error:
            print(f"语法错误: {error}")
            return

        if self.read_mode:
            print(repr(expr))
            return

        try:
            value = expr.eval(env)
        except NameError as error:
            print(f"错误 (名称错误): {error}")
            return
        except TypeError as error:
            print(f"错误 (类型错误): {error}")
            return
        except Exception as error:  # Friendly catch-all for runtime failures.
            print(f"错误 ({type(error).__name__}): {error}")
            return

        if value is None:
            if isinstance(expr, Name):
                print(f"错误 (名称错误): name '{expr.string}' is not defined")
            else:
                print("错误 (名称错误): undefined name")
            return
        print(value)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_mode = '--read' in argv
    REPL(read_mode=read_mode).run()


if __name__ == '__main__':
    main()
