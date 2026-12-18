"""Expression tree, runtime values, and built-in functions."""

import functools
import math
import operator


class Value:
    """Base class for all runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __eq__(self, other):
        if isinstance(other, Number):
            return self.value == other.value
        if isinstance(other, (int, float)) and not isinstance(other, bool):
            return self.value == other
        return NotImplemented

    def __hash__(self):
        return hash(("Number", self.value))

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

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
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        result = self.body.eval(frame)
        if result is None:
            raise NameError(f"name '{_name_of(self.body)}' is not defined")
        return result

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity is the exact number of arguments, or None for variadic functions
    that require at least min_args arguments.
    """

    def __init__(self, name, fn, arity, min_args=0):
        self.name = name
        self.fn = fn
        self.arity = arity
        self.min_args = min_args

    def apply(self, args):
        if self.arity is not None:
            if len(args) != self.arity:
                raise TypeError(
                    f"Invalid arguments: {self.name} expects {self.arity} "
                    f"argument(s), got {len(args)}"
                )
        elif len(args) < self.min_args:
            raise TypeError(
                f"Invalid arguments: {self.name} expects at least "
                f"{self.min_args} argument(s), got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric "
                    f"arguments, got {type(arg).__name__}"
                )
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, arity={self.arity!r})"


def _name_of(expr):
    if isinstance(expr, Name):
        return expr.string
    return repr(expr)


class Expr:
    """Base class for expression tree nodes."""

    def eval(self, env):
        raise NotImplementedError


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __eq__(self, other):
        return isinstance(other, Literal) and self.value == other.value

    def __hash__(self):
        return hash(("Literal", self.value))

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A name reference. Evaluates to None if the name is not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __eq__(self, other):
        return isinstance(other, Name) and self.string == other.string

    def __hash__(self):
        return hash(("Name", self.string))

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A call expression: operator(operands...)."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = self.operator.eval(env)
        if fn is None:
            raise NameError(f"name '{_name_of(self.operator)}' is not defined")
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                raise NameError(f"name '{_name_of(operand)}' is not defined")
            args.append(value)
        if isinstance(fn, (LambdaFunction, PrimitiveFunction)):
            return fn.apply(args)
        raise TypeError(f"'{fn}' is not a function")

    def __eq__(self, other):
        return (isinstance(other, CallExpr)
                and self.operator == other.operator
                and self.operands == other.operands)

    def __hash__(self):
        return hash(("CallExpr", self.operator, tuple(self.operands)))

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda parameters: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __eq__(self, other):
        return (isinstance(other, LambdaExpr)
                and self.parameters == other.parameters
                and self.body == other.body)

    def __hash__(self):
        return hash(("LambdaExpr", tuple(self.parameters), self.body))

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in functions
# ---------------------------------------------------------------------------

def _add(*xs):
    return sum(xs)


def _mul(*xs):
    return functools.reduce(operator.mul, xs, 1)


def _sub(*xs):
    if len(xs) == 1:
        return -xs[0]
    if len(xs) == 2:
        return xs[0] - xs[1]
    raise TypeError("Invalid arguments: - expects 1 or 2 arguments")


def _div(a, b):
    return a / b


def _floordiv(a, b):
    return a // b


def _mod(a, b):
    return a % b


def _pow(a, b):
    result = a ** b
    if isinstance(result, complex):
        raise ValueError("math domain error")
    return result


def _eq(a, b):
    return 1 if a == b else 0


def _ne(a, b):
    return 1 if a != b else 0


def _lt(a, b):
    return 1 if a < b else 0


def _gt(a, b):
    return 1 if a > b else 0


def _le(a, b):
    return 1 if a <= b else 0


def _ge(a, b):
    return 1 if a >= b else 0


# (name, python function, arity or None for variadic, min_args)
_PRIMITIVE_SPECS = [
    ("add", _add, None, 0),
    ("+", _add, None, 0),
    ("sub", lambda a, b: a - b, 2, 0),
    ("-", _sub, None, 1),
    ("mul", _mul, None, 0),
    ("*", _mul, None, 0),
    ("div", _div, 2, 0),
    ("/", _div, 2, 0),
    ("floordiv", _floordiv, 2, 0),
    ("//", _floordiv, 2, 0),
    ("mod", _mod, 2, 0),
    ("%", _mod, 2, 0),
    ("pow", _pow, 2, 0),
    ("**", _pow, 2, 0),
    ("neg", lambda a: -a, 1, 0),
    ("abs", abs, 1, 0),
    ("max", max, None, 1),
    ("min", min, None, 1),
    ("floor", math.floor, 1, 0),
    ("ceil", math.ceil, 1, 0),
    ("round", round, 1, 0),
    ("int", int, 1, 0),
    ("float", float, 1, 0),
    ("eq", _eq, 2, 0),
    ("==", _eq, 2, 0),
    ("ne", _ne, 2, 0),
    ("!=", _ne, 2, 0),
    ("lt", _lt, 2, 0),
    ("<", _lt, 2, 0),
    ("gt", _gt, 2, 0),
    (">", _gt, 2, 0),
    ("<=", _le, 2, 0),
    (">=", _ge, 2, 0),
]

global_env = {
    name: PrimitiveFunction(name, fn, arity, min_args)
    for name, fn, arity, min_args in _PRIMITIVE_SPECS
}
