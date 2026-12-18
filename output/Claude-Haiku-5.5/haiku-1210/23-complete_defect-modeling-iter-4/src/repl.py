"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.reader import read
from src.expr import global_env, LambdaFunction


class REPL:
    """Command-line interactive environment.

    Constructing the object does not start the loop; call run().
    """

    def __init__(self, prompt="PyCombinator> ", read_only=False, history_enabled=True):
        self.prompt = prompt
        self.readOnlyMode = read_only
        self.historyEnabled = history_enabled
        self.env = global_env.copy()
        if history_enabled:
            try:
                import readline  # noqa: F401  (enables history and line editing)
            except ImportError:
                pass

    def handle(self, line):
        """Process one line of input and return the message to display."""
        try:
            expr = read(line)
        except SyntaxError as e:
            return f"语法错误: {e}"

        if self.readOnlyMode:
            return repr(expr)

        try:
            value = expr.eval(self.env)
        except NameError as e:
            return f"未定义的名称: {e}"
        except TypeError as e:
            return f"类型错误: {e}"
        except ZeroDivisionError as e:
            return f"运行时错误: 除数不能为零 ({e})"
        except RecursionError:
            return "运行时错误: 递归深度超出限制"
        except Exception as e:
            return f"运行时错误: {e}"

        if value is None:
            return "错误: 表达式包含未定义的名称"
        return str(value)

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        if self.readOnlyMode:
            print("PyCombinator 解析调试模式 (--read)，输入表达式查看其 repr 表示")
        else:
            print("PyCombinator 解释器，输入表达式执行 (Ctrl-D 或 Ctrl-C 退出)")
        while True:
            try:
                line = input(self.prompt)
            except EOFError:
                print()
                print("再见！")
                break
            except KeyboardInterrupt:
                print()
                print("再见！")
                break

            if not line.strip():
                continue

            try:
                output = self.handle(line)
            except KeyboardInterrupt:
                output = "已中断当前解析或执行"
            print(output)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
