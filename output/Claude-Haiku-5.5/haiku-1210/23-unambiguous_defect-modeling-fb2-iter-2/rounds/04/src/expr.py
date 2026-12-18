"""Expression tree, runtime values, and built-in functions."""

import functools
import math
import operator

from src.buffer import Buffer  # noqa: F401  (kept for convenient access)


# ---------------------------------------------------------------------------
# Runtime values
# ---------------------------------------------------------------------------

class Value:
    """Base class of all runtime values."""

    type_name = "Value"


class Number(Value):
    """A numeric value."""

    type_name = "Number"

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaValue(Value):
    """A user-defined function (closure over an environment)."""

    type_name = "Lambda"

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        new_env = dict(self.env)
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaValue({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity >= 0 means a fixed number of arguments; arity == -1 means
    variadic with at least one argument.
    """

    type_name = "Primitive"

    def __init__(self, name, arity, fn):
        self.name = name
        self.arity = arity
        self.fn = fn

    def apply(self, args):
        if self.arity >= 0:
            if len(args) != self.arity:
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects {self.arity} "
                    f"argument(s), got {len(args)}"
                )
        elif not args:
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects at least one argument"
            )
        return self.fn(args)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


# ---------------------------------------------------------------------------
# Expression tree
# ---------------------------------------------------------------------------

def apply_function(func, args):
    """Apply a callable value to a list of argument values."""
    if isinstance(func, (LambdaValue, PrimitiveFunction)):
        return func.apply(args)
    raise TypeError(
        f"Invalid arguments: {getattr(func, 'type_name', type(func).__name__)} "
        f"value is not callable"
    )


class Expr:
    """Base class of expression nodes."""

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
    """A variable or built-in function reference."""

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
        func = self.operator.eval(env)
        if func is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        return apply_function(func, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluates to a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaValue(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in functions
# ---------------------------------------------------------------------------

def _numbers(name, args):
    """Extract raw Python numbers, raising TypeError on non-numeric arguments."""
    values = []
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: '{name}' expects numeric arguments, "
                f"got {getattr(arg, 'type_name', type(arg).__name__)}"
            )
        values.append(arg.value)
    return values


def _binary(name, op):
    def fn(args):
        x, y = _numbers(name, args)
        return Number(op(x, y))
    return fn


def _unary(name, op):
    def fn(args):
        (x,) = _numbers(name, args)
        return Number(op(x))
    return fn


def _divide(args):
    x, y = _numbers("/", args)
    if y == 0:
        raise ZeroDivisionError("division by zero")
    if isinstance(x, int) and isinstance(y, int) and x % y == 0:
        return Number(x // y)
    return Number(x / y)


def _pow(args):
    x, y = _numbers("**", args)
    result = operator.pow(x, y)
    if isinstance(result, complex):
        raise ValueError("math domain error: result is not a real number")
    return Number(result)


def _variadic_fold(name, op):
    def fn(args):
        values = _numbers(name, args)
        return Number(functools.reduce(op, values))
    return fn


def _minus(args):
    values = _numbers("-", args)
    if len(values) == 1:
        return Number(-values[0])
    return Number(functools.reduce(operator.sub, values))


def _extremum(name, op):
    def fn(args):
        return Number(op(_numbers(name, args)))
    return fn


_ADD = _variadic_fold("+", operator.add)
_MUL = _variadic_fold("*", operator.mul)
_SUB = _binary("-", operator.sub)
_FLOORDIV = _binary("//", operator.floordiv)
_MOD = _binary("%", operator.mod)
_NEG = _unary("neg", operator.neg)

_BUILTIN_SPECS = [
    # Operator symbols
    ("+", -1, _ADD),
    ("-", -1, _minus),
    ("*", -1, _MUL),
    ("/", 2, _divide),
    ("//", 2, _FLOORDIV),
    ("%", 2, _MOD),
    ("**", 2, _pow),
    # Word names
    ("add", -1, _ADD),
    ("sub", 2, _SUB),
    ("mul", -1, _MUL),
    ("div", 2, _divide),
    ("mod", 2, _MOD),
    ("pow", 2, _pow),
    ("neg", 1, _NEG),
    # Long-form aliases
    ("plus", -1, _ADD),
    ("minus", -1, _minus),
    ("times", -1, _MUL),
    ("multiply", -1, _MUL),
    ("multiplication", -1, _MUL),
    ("mult", -1, _MUL),
    ("subtract", 2, _SUB),
    ("subtraction", 2, _SUB),
    ("divide", 2, _divide),
    ("division", 2, _divide),
    ("truediv", 2, _divide),
    ("floordiv", 2, _FLOORDIV),
    ("quotient", 2, _FLOORDIV),
    ("integer_division", 2, _FLOORDIV),
    ("modulo", 2, _MOD),
    ("modulus", 2, _MOD),
    ("remainder", 2, _MOD),
    ("power", 2, _pow),
    ("exp", 2, _pow),
    ("addition", -1, _ADD),
    ("sum", -1, _ADD),
    ("product", -1, _MUL),
    ("negate", 1, _NEG),
    # Other arithmetic
    ("abs", 1, _unary("abs", abs)),
    ("floor", 1, _unary("floor", math.floor)),
    ("ceil", 1, _unary("ceil", math.ceil)),
    ("round", 1, _unary("round", round)),
    ("sqrt", 1, _unary("sqrt", math.sqrt)),
    ("int", 1, _unary("int", int)),
    ("float", 1, _unary("float", float)),
    ("max", -1, _extremum("max", max)),
    ("min", -1, _extremum("min", min)),
]

global_env = {
    _name: PrimitiveFunction(_name, _arity, _fn)
    for _name, _arity, _fn in _BUILTIN_SPECS
}
