"""Evaluator that runs expression trees and reports success or failure."""

from src.expr import global_env


class EvaluationResult:
    """Outcome of evaluating an expression."""

    SUCCESS = "success"
    FAILURE = "failure"

    def __init__(self, status, value=None, errorMessage=""):
        self.status = status
        self.value = value
        self.errorMessage = errorMessage

    def __repr__(self):
        return (
            f"EvaluationResult({self.status!r}, {self.value!r}, "
            f"{self.errorMessage!r})"
        )


class Evaluator:
    """Evaluates expressions in an environment."""

    def __init__(self, env=None):
        self.env = global_env.copy() if env is None else env

    def evaluate(self, expr):
        try:
            value = expr.eval(self.env)
        except RecursionError:
            return EvaluationResult(EvaluationResult.FAILURE, None,
                                    "递归深度超过限制")
        except TypeError as e:
            return EvaluationResult(EvaluationResult.FAILURE, None,
                                    f"类型错误: {e}")
        except ZeroDivisionError:
            return EvaluationResult(EvaluationResult.FAILURE, None,
                                    "数学错误: 除数不能为零")
        except Exception as e:
            return EvaluationResult(EvaluationResult.FAILURE, None,
                                    f"运行时错误: {e}")
        if value is None:
            return EvaluationResult(EvaluationResult.FAILURE, None,
                                    "未定义的变量或函数")
        return EvaluationResult(EvaluationResult.SUCCESS, value, "")
