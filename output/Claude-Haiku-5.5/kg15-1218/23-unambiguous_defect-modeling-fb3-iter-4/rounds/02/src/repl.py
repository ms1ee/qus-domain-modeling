"""Interactive read-eval-print loop for PyCombinator.

Run with:
    python -m src.repl          interactive evaluation
    python -m src.repl --read   read-only mode, shows the repr of parsed expressions
"""

import argparse
import re
import sys

from src.reader import read
from src.expr import global_env

PROMPT = "PyCombinator> "
CONTINUATION_PROMPT = "...        "
BANNER = "PyCombinator 解释器（输入 Ctrl-D 或 Ctrl-C 退出）"
_INCOMPLETE_MESSAGE = "Incomplete expression"
_ASSIGN_PATTERN = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=(?!=)(.*)$", re.DOTALL)
_RESERVED_NAMES = ("lambda",)
_ERROR_LABELS = {
    "SyntaxError": "语法错误",
    "TypeError": "类型错误",
    "NameError": "名称错误",
    "RecursionError": "递归错误",
    "RuntimeError": "运行时错误",
}


class EvaluationResult:
    """Outcome of evaluating one line of input."""

    def __init__(self, success, value=None, name=None, error_type=None,
                 reason=None, column=None):
        self.success = success
        self.value = value
        self.name = name
        self.error_type = error_type
        self.reason = reason
        self.column = column


def format_error(error_type, reason, column=None):
    label = _ERROR_LABELS.get(error_type, "运行时错误")
    message = f"错误 [{label}]: {reason}"
    if column is not None:
        message += f"（位置：第 {column} 个字符）"
    return message


def split_assignment(text):
    """Split 'name = expr' into (name, expr); returns (None, text) otherwise."""
    match = _ASSIGN_PATTERN.match(text)
    if match and match.group(1) not in _RESERVED_NAMES:
        return match.group(1), match.group(2)
    return None, text


def evaluate_text(text, env):
    """Parse and evaluate the input text, returning an EvaluationResult."""
    name, source = split_assignment(text)
    prefix_length = len(text) - len(source)
    try:
        expr = read(source)
    except SyntaxError as error:
        column = getattr(error, "offset", None)
        if column is not None:
            column += prefix_length
        return EvaluationResult(False, error_type="SyntaxError",
                                reason=str(error), column=column)
    try:
        value = expr.eval(env)
    except RecursionError:
        return EvaluationResult(False, error_type="RecursionError",
                                reason="递归深度超出限制")
    except TypeError as error:
        return EvaluationResult(False, error_type="TypeError", reason=str(error))
    except Exception as error:
        reason = str(error) or type(error).__name__
        return EvaluationResult(False, error_type="RuntimeError", reason=reason)
    if value is None:
        return EvaluationResult(False, error_type="NameError",
                                reason="表达式中存在未定义的名称")
    return EvaluationResult(True, value=value, name=name)


def _enable_history():
    try:
        import readline  # noqa: F401  (enables line editing and history)
        return True
    except ImportError:
        return False


class REPL:
    """Interactive environment. Constructing it does not start the loop; call run()."""

    def __init__(self):
        self.prompt = PROMPT
        self.continuation_prompt = CONTINUATION_PROMPT
        self.read_only = False
        self.history_enabled = False
        self.env = global_env.copy()

    def _is_incomplete(self, text):
        source = text if self.read_only else split_assignment(text)[1]
        try:
            read(source)
        except SyntaxError as error:
            return str(error) == _INCOMPLETE_MESSAGE
        return False

    def _read_statement(self):
        """Read one complete statement, prompting for continuation lines if needed."""
        lines = []
        prompt = self.prompt
        while True:
            line = input(prompt)
            lines.append(line)
            text = "\n".join(lines)
            if not text.strip():
                lines = []
                prompt = self.prompt
                continue
            if self._is_incomplete(text):
                prompt = self.continuation_prompt
                continue
            return text

    def _handle(self, text):
        if self.read_only:
            try:
                print(repr(read(text)))
            except SyntaxError as error:
                column = getattr(error, "offset", None)
                print(format_error("SyntaxError", str(error), column))
            return

        result = evaluate_text(text, self.env)
        if not result.success:
            print(format_error(result.error_type, result.reason, result.column))
            return
        if result.name is not None:
            self.env[result.name] = result.value
            print(f"{result.name} = {result.value}")
        else:
            print(result.value)

    def run(self):
        self.history_enabled = _enable_history()
        print(BANNER)
        if self.read_only:
            print("只读模式：显示输入表达式的 repr")
        while True:
            try:
                text = self._read_statement()
            except (EOFError, KeyboardInterrupt):
                print("\n再见！")
                break
            try:
                self._handle(text)
            except KeyboardInterrupt:
                print("\n已中断当前输入")


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 交互式解释器")
    parser.add_argument("--read", action="store_true",
                        help="只读调试模式：显示表达式解析结果的 repr")
    args = parser.parse_args(argv)
    repl = REPL()
    repl.read_only = args.read
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
