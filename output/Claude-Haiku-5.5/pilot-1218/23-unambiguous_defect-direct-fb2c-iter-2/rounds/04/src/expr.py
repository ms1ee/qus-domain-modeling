"""Abstract syntax tree nodes, runtime values, and built-in functions."""

import math


class Value:
    """Base class for runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaFunction(Value):
    """A user-defined function closure created by a lambda expression."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        """Call the lambda with already-evaluated argument values."""
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} "
                f"argument(s) but got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return evaluate(self.body, new_env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def _arity_text(min_args, max_args):
    if max_args is None:
        return f"at least {min_args} argument(s)"
    if min_args == max_args:
        return f"{min_args} argument(s)"
    return f"{min_args} to {max_args} argument(s)"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        """Check arguments and call the Python implementation."""
        count = len(args)
        if count < self.min_args or (
            self.max_args is not None and count > self.max_args
        ):
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects "
                f"{_arity_text(self.min_args, self.max_args)} but got {count}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects number arguments "
                    f"but got a function"
                )
        return Number(self.fn(*[arg.value for arg in args]))

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class Expr:
    """Base class for all expression nodes."""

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
    """A variable or built-in function name.

    eval returns None if the name is not bound in env.
    """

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
        fn = evaluate(self.operator, env)
        args = [evaluate(operand, env) for operand in self.operands]
        return apply_procedure(fn, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluating it creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def evaluate(expr, env):
    """Evaluate an expression, raising NameError for unbound names."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression has no value")
    return value


def apply_procedure(fn, args):
    """Apply a function value to evaluated arguments."""
    if isinstance(fn, (LambdaFunction, PrimitiveFunction)):
        return fn.apply(args)
    raise TypeError(f"Invalid operator: {fn} is not a function")


# ---------------------------------------------------------------------------
# Built-in functions
# ---------------------------------------------------------------------------

def _add(*xs):
    return sum(xs)


def _mul(*xs):
    result = 1
    for x in xs:
        result *= x
    return result


def _sub(a, b=None):
    if b is None:
        return -a
    return a - b


def _div(a, b):
    if b == 0:
        raise ZeroDivisionError("division by zero")
    if isinstance(a, int) and isinstance(b, int) and a % b == 0:
        return a // b
    return a / b


def _floordiv(a, b):
    if b == 0:
        raise ZeroDivisionError("integer division by zero")
    return a // b


def _mod(a, b):
    if b == 0:
        raise ZeroDivisionError("modulo by zero")
    return a % b


def _pow(a, b):
    result = a ** b
    if isinstance(result, complex):
        raise ValueError("math domain error")
    return result


def _neg(a):
    return -a


def _abs(a):
    return abs(a)


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


def _sqrt(a):
    return math.sqrt(a)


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


# Each entry: (names, implementation, min_args, max_args). The first name is
# the primary name; any further names are aliases (e.g. the operator symbols).
_BUILTINS = [
    (("add", "+"), _add, 0, None),
    (("sub", "-"), _sub, 1, 2),
    (("mul", "*"), _mul, 0, None),
    (("div", "/"), _div, 2, 2),
    (("floordiv", "//"), _floordiv, 2, 2),
    (("mod", "%"), _mod, 2, 2),
    (("pow", "**"), _pow, 2, 2),
    (("neg",), _neg, 1, 1),
    (("abs",), _abs, 1, 1),
    (("max",), _max, 1, None),
    (("min",), _min, 1, None),
    (("sqrt",), _sqrt, 1, 1),
    (("floor",), _floor, 1, 1),
    (("ceil",), _ceil, 1, 1),
    (("round",), _round, 1, 1),
    (("int",), _int, 1, 1),
    (("float",), _float, 1, 1),
]

global_env = {}
for _names, _fn, _min_args, _max_args in _BUILTINS:
    _prim = PrimitiveFunction(_names[0], _fn, _min_args, _max_args)
    for _name in _names:
        global_env[_name] = _prim
global_env["pi"] = Number(math.pi)
global_env["e"] = Number(math.e)
