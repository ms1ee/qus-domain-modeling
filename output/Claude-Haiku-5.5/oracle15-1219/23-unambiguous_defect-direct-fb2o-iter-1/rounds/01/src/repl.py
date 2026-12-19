"""Interactive read-eval-print loop for PyCombinator."""

import argparse

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import Name, global_env
from src.reader import read


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.read_only = read_only
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop until Ctrl-D or Ctrl-C at the prompt."""
        mode = "只读调试模式" if self.read_only else "交互模式"
        print(f"PyCombinator 解释器（{mode}）。按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break
            if not line.strip():
                continue
            self.process(line)

    def process(self, line):
        """Parse and (unless read-only) evaluate one line, printing the result or error."""
        try:
            expr = read(line)
        except SyntaxError as error:
            print(f"语法错误: {error}")
            return
        except KeyboardInterrupt:
            print("\n解析已被用户中断")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n求值已被用户中断")
            return
        except NameError as error:
            print(f"未定义的名称: {error}")
            return
        except TypeError as error:
            print(f"类型错误: {error}")
            return
        except RecursionError:
            print("运行错误: 递归深度超出限制")
            return
        except (ArithmeticError, ValueError) as error:
            print(f"数值错误: {error}")
            return
        except Exception as error:
            print(f"运行错误: {error}")
            return

        if value is None:
            name = expr.string if isinstance(expr, Name) else "?"
            print(f"未定义的名称: '{name}'")
            return
        print(value)


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 交互式解释器")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读调试模式：显示表达式解析结果的 repr，不执行求值",
    )
    args = parser.parse_args(argv)
    REPL(read_only=args.read).run()


if __name__ == "__main__":
    main()
