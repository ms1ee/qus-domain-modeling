"""Expression tree (AST), runtime values, built-in functions and evaluation."""

import math


# ---------------------------------------------------------------------------
# Runtime values
# ---------------------------------------------------------------------------

class Value:
    """Base class for all runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


def _arity_text(min_args, max_args):
    if max_args is None:
        return f"至少 {min_args} 个"
    if min_args == max_args:
        return f"{min_args} 个"
    return f"{min_args} 到 {max_args} 个"


class PrimitiveProcedure(Value):
    """A built-in function implemented in Python.

    fn receives the raw Python numbers of the arguments and returns a
    Python number.
    """

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            raise TypeError(
                f"Invalid arguments: 函数 '{self.name}' 需要 "
                f"{_arity_text(self.min_args, self.max_args)}参数，但收到 {n} 个"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: 函数 '{self.name}' 需要数字参数，"
                    f"但收到 {type(arg).__name__}"
                )
        result = self.fn(*[arg.value for arg in args])
        if isinstance(result, complex):
            raise ValueError(f"函数 '{self.name}' 的结果不是实数")
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"


class LambdaProcedure(Value):
    """A user-defined function (closure) created by a lambda expression."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: 函数需要 {len(self.parameters)} 个参数，"
                f"但收到 {len(args)} 个"
            )
        for arg in args:
            if not isinstance(arg, Value):
                raise TypeError("Invalid arguments: 参数不是有效的值")
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return eval_checked(self.body, new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"


def eval_checked(expr, env):
    """Evaluate expr and make sure a value was produced.

    Name.eval returns None for undefined names; this helper turns that into
    a NameError with a specific reason.
    """
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"未定义的名称 '{expr.string}'")
        raise NameError("表达式没有返回值")
    return value


# ---------------------------------------------------------------------------
# Expression nodes
# ---------------------------------------------------------------------------

class Expr:
    """Base class for expression nodes."""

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
        procedure = eval_checked(self.operator, env)
        args = [eval_checked(operand, env) for operand in self.operands]
        if isinstance(procedure, (PrimitiveProcedure, LambdaProcedure)):
            return procedure.apply(args)
        raise TypeError(f"'{procedure}' 不是函数，无法调用")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda p1, p2, ...: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        # Capture a copy of the current environment (closure).
        return LambdaProcedure(self.parameters, self.body, env.copy())

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in functions
# ---------------------------------------------------------------------------

def _add(*xs):
    return sum(xs)


def _mul(*xs):
    return math.prod(xs)


def _sub(*xs):
    if len(xs) == 1:
        return -xs[0]
    return xs[0] - xs[1]


def _div(a, b):
    return a / b


def _mod(a, b):
    return a % b


def _pow(a, b):
    return a ** b


def _neg(a):
    return -a


def _abs(a):
    return abs(a)


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


def _floor(a):
    return math.floor(a)


def _ceil(a):
    return math.ceil(a)


def _round(a):
    return round(a)


def _int(a):
    return int(a)


def _float(a):
    return float(a)


def _sqrt(a):
    return math.sqrt(a)


global_env = {
    "add": PrimitiveProcedure("add", _add, 0, None),
    "mul": PrimitiveProcedure("mul", _mul, 0, None),
    "sub": PrimitiveProcedure("sub", _sub, 1, 2),
    "div": PrimitiveProcedure("div", _div, 2, 2),
    "mod": PrimitiveProcedure("mod", _mod, 2, 2),
    "pow": PrimitiveProcedure("pow", _pow, 2, 2),
    "neg": PrimitiveProcedure("neg", _neg, 1, 1),
    "abs": PrimitiveProcedure("abs", _abs, 1, 1),
    "max": PrimitiveProcedure("max", _max, 1, None),
    "min": PrimitiveProcedure("min", _min, 1, None),
    "floor": PrimitiveProcedure("floor", _floor, 1, 1),
    "ceil": PrimitiveProcedure("ceil", _ceil, 1, 1),
    "round": PrimitiveProcedure("round", _round, 1, 1),
    "int": PrimitiveProcedure("int", _int, 1, 1),
    "float": PrimitiveProcedure("float", _float, 1, 1),
    "sqrt": PrimitiveProcedure("sqrt", _sqrt, 1, 1),
}
