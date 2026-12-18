"""Runtime values, expression tree nodes, and built-in functions."""

import math


# ---------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------

def type_name(value):
    """Return a human readable description of a runtime value's type."""
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    return type(value).__name__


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
    """A function implemented in Python.

    arity is the required number of arguments, or -1 for variadic functions.
    """

    def __init__(self, name, arity, fn):
        self.name = name
        self.arity = arity
        self.fn = fn

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


class LambdaFunction(Value):
    """A user-defined function together with its captured environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    @property
    def parameterCount(self):
        return len(self.parameters)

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

    def __repr__(self):
        return f"{type(self).__name__}()"


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A reference to a variable or built-in function."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        # Returns None when the name is undefined.
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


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
        return apply_value(fn, args)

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


def apply_value(fn, args):
    """Apply a function value to a list of argument values."""
    if isinstance(fn, PrimitiveFunction):
        if fn.arity >= 0 and len(args) != fn.arity:
            raise TypeError(
                f"Invalid arguments: {fn.name} expects {fn.arity} "
                f"argument(s), got {len(args)}"
            )
        return fn.fn(*args)
    if isinstance(fn, LambdaFunction):
        if len(args) != len(fn.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(fn.parameters)} "
                f"argument(s), got {len(args)}"
            )
        frame = dict(fn.env)
        frame.update(zip(fn.parameters, args))
        return fn.body.eval(frame)
    raise TypeError(f"Invalid arguments: '{fn}' is not a function")


# ---------------------------------------------------------------------------
# Built-in functions
# ---------------------------------------------------------------------------

def _numbers(name, args):
    values = []
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: {name} expects numeric arguments, "
                f"got {type_name(arg)}"
            )
        values.append(arg.value)
    return values


def _make_primitive(name, arity, func):
    def call(*args):
        values = _numbers(name, args)
        result = func(*values)
        if isinstance(result, complex):
            raise ValueError(f"{name}: result is not a real number")
        return Number(result)
    return PrimitiveFunction(name, arity, call)


_PRIMITIVE_TABLE = [
    ("add", -1, lambda *xs: sum(xs)),
    ("mul", -1, lambda *xs: math.prod(xs)),
    ("sub", 2, lambda a, b: a - b),
    ("div", 2, lambda a, b: a / b),
    ("mod", 2, lambda a, b: a % b),
    ("pow", 2, lambda a, b: a ** b),
    ("neg", 1, lambda a: -a),
    ("abs", 1, abs),
    ("max", -1, max),
    ("min", -1, min),
    ("sqrt", 1, math.sqrt),
    ("floor", 1, math.floor),
    ("ceil", 1, math.ceil),
    ("round", 1, round),
    ("int", 1, int),
    ("float", 1, float),
]

global_env = {
    _name: _make_primitive(_name, _arity, _func)
    for _name, _arity, _func in _PRIMITIVE_TABLE
}
