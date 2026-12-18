"""Expression AST nodes, runtime values, and built-in functions."""

import math


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    return type(value).__name__


def _eval_required(expr, env):
    """Evaluate expr and make sure it produced a value."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"Undefined name '{expr.string}'")
        raise NameError("Evaluation failed: undefined name in expression")
    return value


# ---------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------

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


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args=0, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def _expected(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.min_args == self.max_args:
            return f"{self.min_args}"
        return f"{self.min_args} to {self.max_args}"

    def apply(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            raise TypeError(
                f"Invalid arguments for '{self.name}': expected {self._expected()} "
                f"argument(s), got {n}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for '{self.name}': expected numbers, "
                    f"got {_type_name(arg)}"
                )
        result = self.fn([arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function closed over its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        return _eval_required(self.body, frame)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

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
        fn = _eval_required(self.operator, env)
        args = [_eval_required(operand, env) for operand in self.operands]
        if isinstance(fn, (PrimitiveFunction, LambdaFunction)):
            return fn.apply(args)
        raise TypeError(f"Invalid arguments: {fn} is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure over the current environment."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in functions
# ---------------------------------------------------------------------------

def _add(xs):
    result = 0
    for x in xs:
        result += x
    return result


def _sub(xs):
    if len(xs) == 1:
        return -xs[0]
    result = xs[0]
    for x in xs[1:]:
        result -= x
    return result


def _mul(xs):
    result = 1
    for x in xs:
        result *= x
    return result


def _div(xs):
    a, b = xs
    if (
        isinstance(a, int)
        and isinstance(b, int)
        and not isinstance(a, bool)
        and not isinstance(b, bool)
        and b != 0
        and a % b == 0
    ):
        return a // b
    return a / b


def _floordiv(xs):
    return xs[0] // xs[1]


def _mod(xs):
    return xs[0] % xs[1]


def _pow(xs):
    result = xs[0] ** xs[1]
    if isinstance(result, complex):
        raise ValueError("math domain error: result is not a real number")
    return result


def _neg(xs):
    return -xs[0]


def _abs(xs):
    return abs(xs[0])


def _max(xs):
    return max(xs)


def _min(xs):
    return min(xs)


def _sqrt(xs):
    return math.sqrt(xs[0])


def _floor(xs):
    return math.floor(xs[0])


def _ceil(xs):
    return math.ceil(xs[0])


def _round(xs):
    return round(xs[0])


def _int(xs):
    return int(xs[0])


def _float(xs):
    return float(xs[0])


global_env = {
    "+": PrimitiveFunction("+", _add, 0, None),
    "-": PrimitiveFunction("-", _sub, 1, None),
    "*": PrimitiveFunction("*", _mul, 0, None),
    "/": PrimitiveFunction("/", _div, 2, 2),
    "//": PrimitiveFunction("//", _floordiv, 2, 2),
    "%": PrimitiveFunction("%", _mod, 2, 2),
    "**": PrimitiveFunction("**", _pow, 2, 2),
    "add": PrimitiveFunction("add", _add, 0, None),
    "sub": PrimitiveFunction("sub", _sub, 1, None),
    "mul": PrimitiveFunction("mul", _mul, 0, None),
    "div": PrimitiveFunction("div", _div, 2, 2),
    "floordiv": PrimitiveFunction("floordiv", _floordiv, 2, 2),
    "mod": PrimitiveFunction("mod", _mod, 2, 2),
    "pow": PrimitiveFunction("pow", _pow, 2, 2),
    "neg": PrimitiveFunction("neg", _neg, 1, 1),
    "abs": PrimitiveFunction("abs", _abs, 1, 1),
    "max": PrimitiveFunction("max", _max, 1, None),
    "min": PrimitiveFunction("min", _min, 1, None),
    "sqrt": PrimitiveFunction("sqrt", _sqrt, 1, 1),
    "floor": PrimitiveFunction("floor", _floor, 1, 1),
    "ceil": PrimitiveFunction("ceil", _ceil, 1, 1),
    "round": PrimitiveFunction("round", _round, 1, 1),
    "int": PrimitiveFunction("int", _int, 1, 1),
    "float": PrimitiveFunction("float", _float, 1, 1),
}
