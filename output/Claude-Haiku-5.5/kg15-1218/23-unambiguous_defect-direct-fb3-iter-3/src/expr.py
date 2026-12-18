"""Expression AST nodes, runtime values, and built-in functions."""

import functools
import math
import operator

# Name of the most recent undefined name encountered during evaluation.
_last_undefined = None


def last_undefined_name():
    """Return the most recent undefined name seen by Name.eval, or None."""
    return _last_undefined


def reset_undefined():
    """Clear the record of the most recent undefined name."""
    global _last_undefined
    _last_undefined = None


# ---------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------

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
    """A user-defined function closing over its defining environment."""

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
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        if self.parameters:
            return f"<lambda {', '.join(self.parameters)}>"
        return "<lambda>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    The wrapped Python function receives plain Python numbers.
    """

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"{self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {expected} argument(s), got {n}"
            )
        numbers = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numeric arguments, got {arg}"
                )
            numbers.append(arg.value)
        return Number(self.fn(*numbers))

    def __str__(self):
        return f"<built-in {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


# ---------------------------------------------------------------------------
# Expression nodes
# ---------------------------------------------------------------------------

class Expr:
    """Base class for expression AST nodes."""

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
    """A variable or function name. Evaluates to None if it is undefined."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        global _last_undefined
        if self.string in env:
            return env[self.string]
        _last_undefined = self.string
        return None

    def __repr__(self):
        return f"Name({self.string!r})"


def _apply(fn, args):
    if isinstance(fn, (PrimitiveFunction, LambdaFunction)):
        return fn.apply(args)
    raise TypeError(f"Invalid arguments: {fn} is not a function")


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = self.operator.eval(env)
        if fn is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        return _apply(fn, args)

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


# ---------------------------------------------------------------------------
# Built-in functions
# ---------------------------------------------------------------------------

def _add(*xs):
    return functools.reduce(operator.add, xs, 0)


def _mul(*xs):
    return functools.reduce(operator.mul, xs, 1)


def _sub(a, b):
    return a - b


def _div(a, b):
    # Exact integer division keeps an integer result; otherwise true division.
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


def _floordiv(a, b):
    return a // b


def _mod(a, b):
    return a % b


def _pow(a, b):
    result = a ** b
    if isinstance(result, complex):
        raise ValueError("result is not a real number")
    return result


def _neg(a):
    return -a


def _abs(a):
    return abs(a)


def _sqrt(a):
    return math.sqrt(a)


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


def _int(a):
    return int(a)


def _float(a):
    return float(a)


def _round(a):
    return round(a)


_ADD = PrimitiveFunction("add", _add, 0, None)
_MUL = PrimitiveFunction("mul", _mul, 0, None)
_SUB = PrimitiveFunction("sub", _sub, 2, 2)
_DIV = PrimitiveFunction("div", _div, 2, 2)
_FLOORDIV = PrimitiveFunction("floordiv", _floordiv, 2, 2)
_MOD = PrimitiveFunction("mod", _mod, 2, 2)
_POW = PrimitiveFunction("pow", _pow, 2, 2)
_NEG = PrimitiveFunction("neg", _neg, 1, 1)

global_env = {
    # Infix operator names used by the parser.
    "+": PrimitiveFunction("+", _add, 2, 2),
    "-": PrimitiveFunction("-", _sub, 2, 2),
    "*": PrimitiveFunction("*", _mul, 2, 2),
    "/": PrimitiveFunction("/", _div, 2, 2),
    "//": PrimitiveFunction("//", _floordiv, 2, 2),
    "%": PrimitiveFunction("%", _mod, 2, 2),
    "**": PrimitiveFunction("**", _pow, 2, 2),
    # Named built-in functions.
    "add": _ADD,
    "plus": _ADD,
    "mul": _MUL,
    "multiply": _MUL,
    "sub": _SUB,
    "subtract": _SUB,
    "div": _DIV,
    "divide": _DIV,
    "truediv": _DIV,
    "floordiv": _FLOORDIV,
    "mod": _MOD,
    "modulo": _MOD,
    "pow": _POW,
    "power": _POW,
    "neg": _NEG,
    "negate": _NEG,
    "abs": PrimitiveFunction("abs", _abs, 1, 1),
    "sqrt": PrimitiveFunction("sqrt", _sqrt, 1, 1),
    "max": PrimitiveFunction("max", _max, 1, None),
    "min": PrimitiveFunction("min", _min, 1, None),
    "int": PrimitiveFunction("int", _int, 1, 1),
    "float": PrimitiveFunction("float", _float, 1, 1),
    "round": PrimitiveFunction("round", _round, 1, 1),
}
