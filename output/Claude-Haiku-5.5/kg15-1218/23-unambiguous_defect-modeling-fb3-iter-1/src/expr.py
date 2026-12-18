"""Expression tree, runtime values and built-in functions for PyCombinator."""
import math


def check_value(value, expr):
    """Raise NameError if an evaluated value is missing (undefined name)."""
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"Undefined name: '{expr.string}'")
        raise NameError("Undefined name")
    return value


def format_number(value):
    """Format a Python number for display (whole floats shown without '.0')."""
    if isinstance(value, float) and math.isfinite(value) and value.is_integer():
        return str(int(value))
    return str(value)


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
        return format_number(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaFunction(Value):
    """A user-defined function with a captured environment (closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        local_env = self.env.copy()
        local_env.update(zip(self.parameters, args))
        result = self.body.eval(local_env)
        return check_value(result, self.body)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r})"


class PrimitiveFunction(Value):
    """A built-in function operating on numeric values.

    arity is the required number of arguments, or None for a variadic
    function that accepts one or more arguments.
    """

    def __init__(self, name, arity, func):
        self.name = name
        self.arity = arity
        self.func = func

    def apply(self, args):
        if self.arity is None:
            if len(args) == 0:
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects at least 1 argument"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {self.arity} "
                f"argument(s), got {len(args)}"
            )
        if not all(isinstance(a, Number) for a in args):
            raise TypeError(
                f"Invalid arguments: '{self.name}' requires numeric arguments"
            )
        return Number(self.func(*[a.value for a in args]))

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


# ---------------------------------------------------------------------------
# Expression nodes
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
    """A name reference. Evaluates to None if the name is not bound."""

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
        fn = check_value(self.operator.eval(env), self.operator)
        args = [check_value(op.eval(env), op) for op in self.operands]
        if isinstance(fn, (LambdaFunction, PrimitiveFunction)):
            return fn.apply(args)
        raise TypeError(f"Invalid arguments: {fn} is not callable")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluates to a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env.copy())

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in functions
# ---------------------------------------------------------------------------

def _add(a, b):
    return a + b


def _sub(a, b):
    return a - b


def _mul(a, b):
    return a * b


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


def _sqrt(a):
    return math.sqrt(a)


_BUILTIN_SPECS = [
    ("+", 2, _add),
    ("-", 2, _sub),
    ("*", 2, _mul),
    ("/", 2, _div),
    ("//", 2, _floordiv),
    ("%", 2, _mod),
    ("**", 2, _pow),
    ("add", 2, _add),
    ("sub", 2, _sub),
    ("mul", 2, _mul),
    ("div", 2, _div),
    ("floordiv", 2, _floordiv),
    ("mod", 2, _mod),
    ("pow", 2, _pow),
    ("max", None, max),
    ("min", None, min),
    ("abs", 1, abs),
    ("neg", 1, lambda a: -a),
    ("sqrt", 1, _sqrt),
    ("floor", 1, math.floor),
    ("ceil", 1, math.ceil),
    ("round", 1, round),
    ("int", 1, int),
    ("float", 1, float),
]

global_env = {
    name: PrimitiveFunction(name, arity, func)
    for name, arity, func in _BUILTIN_SPECS
}
