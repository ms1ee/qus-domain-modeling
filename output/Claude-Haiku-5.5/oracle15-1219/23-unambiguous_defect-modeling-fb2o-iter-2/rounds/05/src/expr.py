"""Expression tree, runtime values, built-in functions and evaluation."""

import math
import operator
from functools import reduce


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

    def __eq__(self, other):
        if isinstance(other, Number):
            return self.value == other.value
        if isinstance(other, (int, float)) and not isinstance(other, bool):
            return self.value == other
        return NotImplemented

    def __hash__(self):
        return hash(self.value)


class LambdaFunction(Value):
    """A user-defined function together with the environment it captured."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    ``arity`` is the required number of arguments, or None for a variadic
    function that accepts one or more arguments.
    """

    def __init__(self, name, arity, function):
        self.name = name
        self.arity = arity
        self.function = function

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, PrimitiveFunction):
        return "built-in function"
    return type(value).__name__


def apply_procedure(procedure, args):
    """Apply a function value to a list of argument values."""
    if isinstance(procedure, PrimitiveFunction):
        if procedure.arity is None:
            if len(args) < 1:
                raise TypeError(
                    f"Invalid arguments: {procedure.name} expects at least 1 argument, got 0"
                )
        elif len(args) != procedure.arity:
            raise TypeError(
                f"Invalid arguments: {procedure.name} expects {procedure.arity} "
                f"argument(s), got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {procedure.name} expects number arguments, "
                    f"got {_type_name(arg)}"
                )
        result = procedure.function(*[arg.value for arg in args])
        return Number(result)

    if isinstance(procedure, LambdaFunction):
        if len(args) != len(procedure.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(procedure.parameters)} "
                f"argument(s), got {len(args)}"
            )
        frame = procedure.env.copy()
        frame.update(zip(procedure.parameters, args))
        return evaluate(procedure.body, frame)

    raise TypeError(f"Invalid arguments: {_type_name(procedure)} is not callable")


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

class Expr:
    """Base class for abstract syntax tree nodes."""

    def eval(self, env):
        raise NotImplementedError

    def __hash__(self):
        return hash(repr(self))


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __eq__(self, other):
        if not isinstance(other, Literal):
            return NotImplemented
        return self.value == other.value

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A reference to a name. Evaluates to None if the name is not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __eq__(self, other):
        if not isinstance(other, Name):
            return NotImplemented
        return self.string == other.string

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        procedure = evaluate(self.operator, env)
        args = [evaluate(operand, env) for operand in self.operands]
        return apply_procedure(procedure, args)

    def __eq__(self, other):
        if not isinstance(other, CallExpr):
            return NotImplemented
        return self.operator == other.operator and self.operands == other.operands

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __eq__(self, other):
        if not isinstance(other, LambdaExpr):
            return NotImplemented
        return self.parameters == other.parameters and self.body == other.body

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def evaluate(expr, env):
    """Evaluate an expression, reporting unbound names as NameError."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression has no value")
    return value


# ---------------------------------------------------------------------------
# Built-in functions
# ---------------------------------------------------------------------------

def _add(*xs):
    return reduce(operator.add, xs)


def _mul(*xs):
    return reduce(operator.mul, xs)


def _sub(first, *rest):
    if not rest:
        return -first
    result = first
    for x in rest:
        result = result - x
    return result


_ADD_NAMES = ("+", "add", "plus", "addition")
_SUB_NAMES = ("-", "sub", "subtract", "minus", "subtraction")
_MUL_NAMES = ("*", "mul", "multiply", "times", "multiplication")
_DIV_NAMES = ("/", "div", "divide", "division", "truediv")
_FLOORDIV_NAMES = ("//", "floordiv", "floor_divide", "integer_division", "idiv")
_MOD_NAMES = ("%", "mod", "modulo", "remainder")
_POW_NAMES = ("**", "pow", "power", "exp")
_NEG_NAMES = ("neg", "negate", "negative")

_BUILTIN_SPECS = []
for _names, _arity, _fn in [
    (_ADD_NAMES, None, _add),
    (_SUB_NAMES, None, _sub),
    (_MUL_NAMES, None, _mul),
    (_DIV_NAMES, 2, operator.truediv),
    (_FLOORDIV_NAMES, 2, operator.floordiv),
    (_MOD_NAMES, 2, operator.mod),
    (_POW_NAMES, 2, operator.pow),
    (_NEG_NAMES, 1, operator.neg),
    (("abs", "absolute"), 1, abs),
    (("max", "maximum"), None, max),
    (("min", "minimum"), None, min),
    (("floor",), 1, math.floor),
    (("ceil",), 1, math.ceil),
    (("trunc",), 1, math.trunc),
    (("round",), 1, round),
    (("int",), 1, int),
    (("float",), 1, float),
]:
    for _name in _names:
        _BUILTIN_SPECS.append((_name, _arity, _fn))

global_env = {
    _name: PrimitiveFunction(_name, _arity, _fn)
    for _name, _arity, _fn in _BUILTIN_SPECS
}
