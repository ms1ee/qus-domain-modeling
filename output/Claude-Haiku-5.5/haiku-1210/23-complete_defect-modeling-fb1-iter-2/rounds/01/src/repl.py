"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables line editing and history when available)
except ImportError:
    pass

from src.expr import global_env, Number
from src.reader import read


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.read_only = read_only
        self.prompt = "PyCombinator> "
        self.history = []
        self.parsing_status = "idle"
        self.env = global_env.copy()

    def process(self, line):
        """Parse (and, unless read-only, evaluate) one line.

        Returns (success, display_text).
        """
        try:
            self.parsing_status = "parsing"
            expr = read(line)
            self.parsing_status = "idle"
            if self.read_only:
                return True, repr(expr)
            self.parsing_status = "evaluating"
            value = expr.eval(self.env.copy())
            self.parsing_status = "idle"
        except SyntaxError as err:
            self.parsing_status = "idle"
            return False, f"语法错误: {err}"
        except TypeError as err:
            self.parsing_status = "idle"
            return False, f"类型错误: {err}"
        except ZeroDivisionError as err:
            self.parsing_status = "idle"
            return False, f"运行时错误: {err}"
        except RecursionError:
            self.parsing_status = "idle"
            return False, "运行时错误: 递归层次过深"
        except Exception as err:  # noqa: BLE001
            self.parsing_status = "idle"
            return False, f"运行时错误: {err}"

        if value is None:
            return False, "错误: 存在未定义的名称或求值失败"
        if isinstance(value, Number):
            return True, str(value)
        return True, str(value)

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        mode = "读取模式（仅显示 repr）" if self.read_only else "交互模式"
        print(f"PyCombinator 解释器 - {mode}")
        print("输入表达式后回车执行，Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            stripped = line.strip()
            if not stripped:
                continue
            if stripped in ('quit', 'exit'):
                break
            self.history.append(line)
            try:
                _, text = self.process(stripped)
            except KeyboardInterrupt:
                self.parsing_status = "idle"
                print("\n已中断当前操作")
                continue
            print(text)


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    read_only = False
    for arg in args:
        if arg == '--read':
            read_only = True
        else:
            print(f"无效参数: {arg}。可用参数: --read")
            return 2
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
