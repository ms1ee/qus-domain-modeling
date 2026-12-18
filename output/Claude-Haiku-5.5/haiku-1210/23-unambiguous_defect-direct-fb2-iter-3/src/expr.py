"""Expressions, runtime values, the evaluator and built-in functions."""

import math
import operator
from functools import reduce


class Value:
    """Base class of all runtime values."""


def _format_number(value):
    """Format a numeric value for display: integral finite floats show no decimal point."""
    if isinstance(value, float) and math.isfinite(value) and value.is_integer():
        return str(int(value))
    return str(value)


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return _format_number(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveProcedure(Value):
    """A built-in function implemented in Python.

    fn receives the list of argument Values and returns a Value.
    """

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def apply(self, args):
        return self.fn(args)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Value):
    """A user-defined function closed over its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (PrimitiveProcedure, LambdaProcedure)):
        return "function"
    return type(value).__name__


def apply_procedure(proc, args):
    """Apply a procedure Value to a list of argument Values."""
    if isinstance(proc, PrimitiveProcedure):
        return proc.apply(args)
    if isinstance(proc, LambdaProcedure):
        if len(args) != len(proc.parameters):
            raise TypeError(
                f"Invalid arguments: function expects {len(proc.parameters)} "
                f"argument(s), got {len(args)}"
            )
        frame = proc.env.copy()
        frame.update(zip(proc.parameters, args))
        return proc.body.eval(frame)
    raise TypeError(f"Invalid arguments: {_type_name(proc)} '{proc}' is not callable")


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
    """A name reference. Evaluates to None if the name is not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A call expression: operator(operand, ...)."""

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
        return apply_procedure(fn, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda parameters: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _numeric(name, func, min_args, max_args=None):
    """Create a primitive that applies func to the raw values of Number arguments."""

    def apply(args):
        n = len(args)
        if n < min_args or (max_args is not None and n > max_args):
            raise TypeError(
                f"Invalid arguments for '{name}': wrong number of arguments ({n})"
            )
        for a in args:
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments for '{name}': expected number, "
                    f"got {_type_name(a)}"
                )
        result = func(*[a.value for a in args])
        if isinstance(result, complex):
            raise ValueError(f"'{name}' produced a complex result")
        return Number(result)

    return PrimitiveProcedure(name, apply)


def _ifelse(args):
    """ifelse(predicate, then, else): a non-zero predicate selects 'then'.

    A selected function value is called with no arguments and its result is returned;
    a selected plain number is returned as is.
    """
    if len(args) != 3:
        raise TypeError(
            f"Invalid arguments for 'ifelse': wrong number of arguments ({len(args)})"
        )
    pred = args[0]
    if not isinstance(pred, Number):
        raise TypeError(
            f"Invalid arguments for 'ifelse': predicate must be number, "
            f"got {_type_name(pred)}"
        )
    chosen = args[1] if pred.value else args[2]
    if isinstance(chosen, (PrimitiveProcedure, LambdaProcedure)):
        return apply_procedure(chosen, [])
    return chosen


def _minus(a, *rest):
    if not rest:
        return -a
    return reduce(operator.sub, rest, a)


def _div(a, b):
    """Division: returns an int when both operands are ints and the division is exact."""
    if isinstance(a, int) and isinstance(b, int) and b != 0 and a % b == 0:
        return a // b
    return a / b


_ADD = lambda *xs: reduce(operator.add, xs, 0)
_MUL = lambda *xs: reduce(operator.mul, xs, 1)
_NEG = lambda a: -a
_ABS = lambda a: abs(a)
_MAX = lambda *xs: max(xs)
_MIN = lambda *xs: min(xs)
_FLOORDIV = lambda a, b: a // b
_MOD = lambda a, b: a % b
_POW = lambda a, b: a ** b
_SUB = lambda a, b: a - b
_INT = lambda a: int(a)
_FLOAT = lambda a: float(a)
_ROUND = lambda *xs: round(*xs)
_EQ = lambda a, b: int(a == b)
_LT = lambda a, b: int(a < b)
_GT = lambda a, b: int(a > b)
_LE = lambda a, b: int(a <= b)
_GE = lambda a, b: int(a >= b)

_BUILTIN_SPECS = [
    # Alphabetic names
    ("add", _ADD, 0, None),
    ("mul", _MUL, 0, None),
    ("sub", _SUB, 2, 2),
    ("div", _div, 2, 2),
    ("floordiv", _FLOORDIV, 2, 2),
    ("mod", _MOD, 2, 2),
    ("pow", _POW, 2, 2),
    ("neg", _NEG, 1, 1),
    ("abs", _ABS, 1, 1),
    ("max", _MAX, 1, None),
    ("min", _MIN, 1, None),
    ("int", _INT, 1, 1),
    ("float", _FLOAT, 1, 1),
    ("round", _ROUND, 1, 2),
    ("eq", _EQ, 2, 2),
    ("lt", _LT, 2, 2),
    ("gt", _GT, 2, 2),
    ("le", _LE, 2, 2),
    ("ge", _GE, 2, 2),
    # Operator symbols
    ("+", _ADD, 0, None),
    ("*", _MUL, 0, None),
    ("-", _minus, 1, None),
    ("/", _div, 2, 2),
    ("//", _FLOORDIV, 2, 2),
    ("%", _MOD, 2, 2),
    ("**", _POW, 2, 2),
    ("==", _EQ, 2, 2),
    ("<", _LT, 2, 2),
    (">", _GT, 2, 2),
    ("<=", _LE, 2, 2),
    (">=", _GE, 2, 2),
    # Common alternative spellings of the arithmetic operations
    ("addition", _ADD, 0, None),
    ("plus", _ADD, 0, None),
    ("sum", _ADD, 0, None),
    ("multiply", _MUL, 0, None),
    ("times", _MUL, 0, None),
    ("product", _MUL, 0, None),
    ("subtract", _SUB, 2, 2),
    ("minus", _minus, 1, None),
    ("difference", _SUB, 2, 2),
    ("divide", _div, 2, 2),
    ("truediv", _div, 2, 2),
    ("quotient", _FLOORDIV, 2, 2),
    ("modulo", _MOD, 2, 2),
    ("remainder", _MOD, 2, 2),
    ("power", _POW, 2, 2),
    ("negate", _NEG, 1, 1),
    ("negative", _NEG, 1, 1),
    ("absolute", _ABS, 1, 1),
    ("maximum", _MAX, 1, None),
    ("minimum", _MIN, 1, None),
    ("equal", _EQ, 2, 2),
    ("less", _LT, 2, 2),
    ("greater", _GT, 2, 2),
]

global_env = {}
for _name, _func, _min, _max in _BUILTIN_SPECS:
    global_env[_name] = _numeric(_name, _func, _min, _max)
global_env["ifelse"] = PrimitiveProcedure("ifelse", _ifelse)
