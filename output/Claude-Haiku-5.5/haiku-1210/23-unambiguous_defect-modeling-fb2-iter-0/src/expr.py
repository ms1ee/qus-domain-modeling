"""Expression tree (AST) nodes, runtime values and the built-in environment."""

import math
import operator
from functools import reduce


class Value:
    """Base class of all runtime values."""

    type_name = "value"

    def apply(self, args):
        raise TypeError(f"Invalid arguments: {self} is not a function")


class Number(Value):
    """A numeric value."""

    type_name = "number"

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"

    def __eq__(self, other):
        if isinstance(other, Number):
            return self.value == other.value
        if isinstance(other, (int, float)) and not isinstance(other, bool):
            return self.value == other
        return NotImplemented

    def __hash__(self):
        return hash(self.value)


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity is the required number of arguments, or None for variadic
    functions that accept one or more arguments.
    """

    type_name = "primitive"

    def __init__(self, name, fn, arity):
        self.name = name
        self.fn = fn
        self.arity = arity

    def apply(self, args):
        if self.arity is None:
            if len(args) == 0:
                raise TypeError(
                    f"Invalid arguments: {self.name} requires at least one argument")
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} argument(s), "
                f"got {len(args)}")
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric arguments, "
                    f"got {arg.type_name}")
        return Number(self.fn(*[arg.value for arg in args]))

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaValue(Value):
    """A user-defined function together with its closure environment."""

    type_name = "lambda"

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}")
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        return self.body.eval(frame)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaValue({self.parameters!r}, {self.body!r})"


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
    """A function call. Evaluates to None if any sub-expression is unresolved."""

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
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaValue(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _power(a, b):
    result = a ** b
    if isinstance(result, complex):
        raise ValueError("result is not a real number")
    return result


def _divide(a, b):
    """Division that yields an int when both operands are ints and the division is exact."""
    if isinstance(a, int) and isinstance(b, int) and b != 0 and a % b == 0:
        return a // b
    return a / b


def _add(*xs):
    return reduce(operator.add, xs)


def _sub(first, *rest):
    if not rest:
        return -first
    return reduce(operator.sub, rest, first)


def _mul(*xs):
    return reduce(operator.mul, xs)


def _div(first, *rest):
    if not rest:
        return _divide(1, first)
    return reduce(_divide, rest, first)


# (names, python function, arity); arity None means variadic.
_BUILTIN_SPECS = [
    (("add", "+"), _add, None),
    (("sub", "subtract", "-"), _sub, None),
    (("mul", "multiply", "*"), _mul, None),
    (("div", "divide", "/"), _div, None),
    (("floordiv", "//", "quotient"), operator.floordiv, 2),
    (("mod", "%", "modulo", "remainder"), operator.mod, 2),
    (("pow", "power", "**", "expt"), _power, 2),
    (("neg", "negate"), operator.neg, 1),
    (("abs", "absolute"), abs, 1),
    (("max", "maximum"), max, None),
    (("min", "minimum"), min, None),
    (("sqrt",), math.sqrt, 1),
    (("floor",), math.floor, 1),
    (("ceil",), math.ceil, 1),
    (("round",), round, None),
    (("int", "to_int"), int, 1),
    (("float", "to_float"), float, 1),
]

global_env = {}
for _names, _fn, _arity in _BUILTIN_SPECS:
    _prim = PrimitiveFunction(_names[0], _fn, _arity)
    for _name in _names:
        global_env[_name] = _prim
