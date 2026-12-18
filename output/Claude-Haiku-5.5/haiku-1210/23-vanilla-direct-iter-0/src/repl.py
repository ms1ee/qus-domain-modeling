"""Interactive read-eval-print loop for PyCombinator."""

import sys

from .expr import global_env
from .reader import read

try:  # Enables history and line editing where available.
    import readline  # noqa: F401
except ImportError:
    pass


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = ">"
        self.read_only = False
        self.env = global_env.copy()

    def run(self):
        """Start the read-eval-print loop until the user exits."""
        if not self.read_only:
            print("PyCombinator 解释器。输入表达式后回车执行，Ctrl-D 退出。")
        while True:
            try:
                line = input(f"{self.prompt} ")
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print("\n已中断。输入 exit 或按 Ctrl-D 退出。")
                continue
            stripped = line.strip()
            if not stripped:
                continue
            if stripped in ("exit", "quit"):
                break
            self.process(line)
        print("再见！")

    def process(self, line):
        """Parse and (unless in read-only mode) evaluate one line, printing the result."""
        try:
            expr = read(line)
        except KeyboardInterrupt:
            print("解析已被用户中断。")
            return
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
            if value is None:
                raise NameError("expression refers to an undefined name")
            print(str(value))
        except KeyboardInterrupt:
            print("求值已被用户中断。")
        except RecursionError:
            print("运行错误: 递归深度超出限制")
        except NameError as e:
            print(f"名称错误: {e}")
        except TypeError as e:
            print(f"类型错误: {e}")
        except ZeroDivisionError as e:
            print(f"除零错误: {e}")
        except (ValueError, OverflowError) as e:
            print(f"数值错误: {e}")
        except Exception as e:  # noqa: BLE001 - keep the REPL alive
            print(f"运行错误: {e}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    repl = REPL()
    for arg in argv:
        if arg == "--read":
            repl.read_only = True
        elif arg in ("-h", "--help"):
            print("用法: python -m src.repl [--read]")
            return 0
        else:
            print(f"无效参数: {arg}")
            print("用法: python -m src.repl [--read]")
            return 2
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
