"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.expr import global_env, Value
from src.reader import read

try:
    import readline  # noqa: F401  (enables history and line editing)
    _HAS_READLINE = True
except ImportError:
    _HAS_READLINE = False


class REPL:
    """Command-line interactive environment."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.readOnlyMode = read_only
        self.historyEnabled = _HAS_READLINE

    def evaluate_line(self, line):
        """Process one line of input.

        Returns a tuple (is_success, text) where text is the display output.
        """
        try:
            expr = read(line)
        except SyntaxError as exc:
            return False, f"语法错误: {exc}"
        except Exception as exc:  # defensive
            return False, f"解析错误: {exc}"

        if self.readOnlyMode:
            return True, repr(expr)

        try:
            value = expr.eval(global_env.copy())
        except TypeError as exc:
            return False, f"类型错误: {exc}"
        except ZeroDivisionError as exc:
            return False, f"数学错误: {exc}"
        except RecursionError:
            return False, "运行时错误: 递归深度超出限制"
        except Exception as exc:
            return False, f"运行时错误: {exc}"

        if value is None:
            return False, "错误: 存在未定义的名称或表达式无效"
        if isinstance(value, Value):
            return True, str(value)
        return True, str(value)

    def run(self):
        """Start the interactive loop."""
        mode = "（只读调试模式）" if self.readOnlyMode else ""
        print(f"PyCombinator 解释器{mode}，输入表达式后回车执行，Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                break
            if not line.strip():
                continue
            try:
                _, text = self.evaluate_line(line)
            except KeyboardInterrupt:
                print("\n已中断")
                continue
            print(text)
        print("再见！")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
