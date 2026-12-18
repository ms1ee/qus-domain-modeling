"""Expression tree, runtime values, and evaluation for PyCombinator."""

import operator as _operator


class Value:
    """Base class of all runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


def describe(value):
    """Return a human-readable (Chinese) type name for a runtime value."""
    if isinstance(value, Number):
        return "数值"
    if isinstance(value, LambdaFunction):
        return "Lambda 函数"
    if isinstance(value, PrimitiveFunction):
        return "原始函数"
    return type(value).__name__


class LambdaFunction(Value):
    """A user-defined function with a captured environment (closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: 参数个数不匹配，期望 {len(self.parameters)} 个参数，"
                f"实际传入 {len(args)} 个"
            )
        local_env = self.env.copy()
        local_env.update(zip(self.parameters, args))
        return eval_strict(self.body, local_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def _expected_text(self):
        if self.max_args is None:
            return f"至少 {self.min_args}"
        if self.min_args == self.max_args:
            return f"{self.min_args}"
        return f"{self.min_args} 到 {self.max_args}"

    def apply(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            raise TypeError(
                f"Invalid arguments: 参数个数不匹配，'{self.name}' 期望 "
                f"{self._expected_text()} 个参数，实际传入 {n} 个"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: 类型不匹配，'{self.name}' 需要数值参数，"
                    f"实际为 {describe(arg)}"
                )
        return Number(self.fn(*(arg.value for arg in args)))

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


def eval_strict(expr, env):
    """Evaluate an expression, raising NameError if it yields no value."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"未定义的名称 '{expr.string}'")
        raise NameError("表达式引用了未定义的名称")
    return value


class Expr:
    """Base class of all expression nodes."""

    def eval(self, env):
        raise NotImplementedError


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A variable or built-in function name."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        func = eval_strict(self.operator, env)
        args = [eval_strict(operand, env) for operand in self.operands]
        if isinstance(func, (LambdaFunction, PrimitiveFunction)):
            return func.apply(args)
        raise TypeError(
            f"Invalid arguments: 类型不匹配，{describe(func)} 不是可调用的函数"
        )

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _to_int(x):
    return int(x)


def _to_float(x):
    return float(x)


global_env = {
    "add": PrimitiveFunction("add", _operator.add, 2, 2),
    "sub": PrimitiveFunction("sub", _operator.sub, 2, 2),
    "mul": PrimitiveFunction("mul", _operator.mul, 2, 2),
    "truediv": PrimitiveFunction("truediv", _operator.truediv, 2, 2),
    "floordiv": PrimitiveFunction("floordiv", _operator.floordiv, 2, 2),
    "mod": PrimitiveFunction("mod", _operator.mod, 2, 2),
    "pow": PrimitiveFunction("pow", _operator.pow, 2, 2),
    "abs": PrimitiveFunction("abs", abs, 1, 1),
    "max": PrimitiveFunction("max", lambda *xs: max(xs), 1, None),
    "min": PrimitiveFunction("min", lambda *xs: min(xs), 1, None),
    "round": PrimitiveFunction(
        "round",
        lambda x, n=None: round(x, n) if n is not None else round(x),
        1,
        2,
    ),
    "int": PrimitiveFunction("int", _to_int, 1, 1),
    "float": PrimitiveFunction("float", _to_float, 1, 1),
}
