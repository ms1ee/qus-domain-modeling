"""Interactive read-eval-print loop for PyCombinator."""

import sys
from dataclasses import dataclass

from .expr import Expr, global_env
from .reader import INCOMPLETE, read

BANNER = "PyCombinator 解释器 (输入 :help 查看帮助，:quit 或 Ctrl-D 退出，Ctrl-C 退出)"
READ_BANNER = "PyCombinator 只读调试模式：仅解析表达式并显示其 Python 表示 (Ctrl-D 退出)"
HELP_TEXT = """\
语法示例:
  1, 2.5, .5, 1e3              数值字面量（负数可写作 -2）
  +(1, 2)                      函数调用，运算符本身也是函数名
  (lambda x, y: *(x, y))(3, 4) 匿名函数及立即调用
  (lambda: 42)()               无参数 lambda
  (lambda f: f(f, 5))(lambda f, n: n)  高阶函数与自应用
内置函数:
  + - * / %  add sub mul div mod  pow neg abs
  max min sqrt floor ceil round int float
"""
USAGE = "用法: python -m src.repl [--read] [--debug]"


@dataclass
class EvaluationResult:
    is_success: bool
    repr_text: str
    error_kind: str = ""

    def render(self):
        if self.is_success:
            return self.repr_text
        return f"错误[{self.error_kind}]: {self.repr_text}"


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False, debug=False, prompt="PyCombinator> ", history_enabled=True):
        self.prompt = prompt
        self.continuation_prompt = "...    "
        self.read_only_mode = read_only
        self.debug_mode = debug
        self.history_enabled = history_enabled
        self.history = []

    def parse(self, text):
        """Parse source text into an expression; raises SyntaxError on failure."""
        return read(text)

    def evaluate(self, expr):
        """Evaluate an expression in a fresh copy of the global environment."""
        env = global_env.copy()
        try:
            value = expr.eval(env)
        except RecursionError:
            return EvaluationResult(False, "递归深度超出限制", "运行时错误")
        except TypeError as exc:
            return EvaluationResult(False, str(exc), "类型错误")
        except ZeroDivisionError as exc:
            return EvaluationResult(False, f"除数不能为零 ({exc})", "运算错误")
        except (ValueError, OverflowError) as exc:
            return EvaluationResult(False, str(exc), "数值错误")
        if value is None:
            return EvaluationResult(False, "表达式中包含未定义的名称或函数", "名称错误")
        return EvaluationResult(True, str(value))

    def run_expression(self, expr: Expr):
        """Produce the displayed output for a parsed expression."""
        if self.read_only_mode:
            return repr(expr)
        lines = []
        if self.debug_mode:
            lines.append(f"Python 表示: {expr!r}")
        lines.append(self.evaluate(expr).render())
        return "\n".join(lines)

    def start(self):
        """Run the interactive loop until the user exits."""
        if self.history_enabled:
            try:
                import readline  # noqa: F401  (enables line editing and history)
            except ImportError:
                pass
        print(READ_BANNER if self.read_only_mode else BANNER)

        pending = []
        while True:
            prompt = self.continuation_prompt if pending else self.prompt
            try:
                line = input(prompt)
            except EOFError:
                print()
                print("再见！")
                break
            except KeyboardInterrupt:
                print()
                if pending:
                    pending = []
                    print("已取消未完成的输入。")
                    continue
                print("再见！")
                break

            if not pending:
                stripped = line.strip()
                if not stripped:
                    continue
                if stripped in (":quit", ":exit"):
                    print("再见！")
                    break
                if stripped == ":help":
                    print(HELP_TEXT)
                    continue

            pending.append(line)
            text = "\n".join(pending)
            try:
                expr = self.parse(text)
            except SyntaxError as exc:
                if str(exc) == INCOMPLETE:
                    continue
                pending = []
                print(f"语法错误: {exc}")
                continue
            pending = []
            self.history.append(text)
            try:
                print(self.run_expression(expr))
            except KeyboardInterrupt:
                print("\n已中断当前计算。")


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    unknown = [arg for arg in args if arg not in ("--read", "--debug")]
    if unknown:
        print(f"输入的参数无效: {' '.join(unknown)}")
        print(USAGE)
        return 2
    repl = REPL(read_only="--read" in args, debug="--debug" in args)
    repl.start()
    return 0


if __name__ == "__main__":
    sys.exit(main())
