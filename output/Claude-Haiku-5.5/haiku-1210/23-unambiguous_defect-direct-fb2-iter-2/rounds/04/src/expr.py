"""Expression trees, runtime values, built-in functions and evaluation."""

import math


def _type_name(value):
    if isinstance(value, Number):
        return "数值"
    if isinstance(value, Value):
        return "函数"
    return type(value).__name__


def _format_number(value):
    """Format a numeric value for display; integral floats show without '.0'."""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


class Value:
    """Base class of all runtime values."""

    def apply(self, args):
        raise TypeError("Invalid arguments: 该值不是函数，无法调用")


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return _format_number(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveProcedure(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            if self.max_args is None:
                expected = f"至少 {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"{self.min_args}"
            else:
                expected = f"{self.min_args} 到 {self.max_args}"
            raise TypeError(
                f"Invalid arguments: 函数 '{self.name}' 需要 {expected} 个参数，但收到 {count} 个"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: 类型不匹配，函数 '{self.name}' 只接受数值参数，"
                    f"但收到 {_type_name(arg)}"
                )
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Value):
    """A user-defined function closing over its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: 函数需要 {len(self.parameters)} 个参数，但收到 {len(args)} 个"
            )
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        result = self.body.eval(frame)
        if result is None:
            if isinstance(self.body, Name):
                raise NameError(f"未定义的名称: '{self.body.string}'")
            raise NameError("未定义的名称")
        return result

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class of all expression nodes."""

    def eval(self, env):
        raise NotImplementedError


def _eval_operand(expr, env):
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"未定义的名称: '{expr.string}'")
        raise NameError("未定义的名称")
    return value


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A variable or function name."""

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
        fn = _eval_operand(self.operator, env)
        args = [_eval_operand(operand, env) for operand in self.operands]
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaProcedure(list(self.parameters), self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _exact_div(a, b):
    """True division that yields an int when both operands are ints and the division is exact."""
    if isinstance(a, int) and isinstance(b, int) and a % b == 0:
        return a // b
    return a / b


def _add(*xs):
    return sum(xs)


def _sub(a, *rest):
    if not rest:
        return -a
    result = a
    for b in rest:
        result = result - b
    return result


def _mul(*xs):
    return math.prod(xs)


def _div(a, *rest):
    if not rest:
        return _exact_div(1, a)
    result = a
    for b in rest:
        result = _exact_div(result, b)
    return result


def _floordiv(a, b):
    return a // b


def _mod(a, b):
    return a % b


def _pow(a, b):
    result = a ** b
    if isinstance(result, complex):
        raise ValueError("结果不是实数")
    return result


_BUILTINS = (
    (("add", "+", "plus", "addition"), _add, 0, None),
    (("sub", "-", "minus", "subtract"), _sub, 1, None),
    (("mul", "*", "times", "multiply"), _mul, 0, None),
    (("div", "/", "divide", "truediv"), _div, 1, None),
    (("floordiv", "//", "floor_div"), _floordiv, 2, 2),
    (("mod", "%", "modulo"), _mod, 2, 2),
    (("pow", "**", "power"), _pow, 2, 2),
    (("max",), max, 1, None),
    (("min",), min, 1, None),
    (("abs",), abs, 1, 1),
    (("int",), int, 1, 1),
    (("float",), float, 1, 1),
    (("round",), round, 1, 2),
    (("floor",), math.floor, 1, 1),
    (("ceil",), math.ceil, 1, 1),
    (("sqrt",), math.sqrt, 1, 1),
)

global_env = {}
for _names, _fn, _lo, _hi in _BUILTINS:
    _proc = PrimitiveProcedure(_names[0], _fn, _lo, _hi)
    for _n in _names:
        global_env[_n] = _proc
global_env["pi"] = Number(math.pi)
