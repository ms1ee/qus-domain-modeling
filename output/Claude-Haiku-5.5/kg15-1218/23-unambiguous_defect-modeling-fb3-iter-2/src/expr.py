"""Expression tree, runtime values, evaluation and the built-in environment."""

import math
import operator


class Value:
    """Base class of all runtime values."""


def _format_number(value):
    """Format a numeric value; integral floats are shown without a fractional part."""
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


class LambdaFunction(Value):
    """A user-defined function together with its captured environment (closure)."""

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
        result = self.body.eval(frame)
        return require_value(result, self.body)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity is the number of arguments; -1 means one or more arguments.
    """

    def __init__(self, name, fn, arity):
        self.name = name
        self.fn = fn
        self.arity = arity

    def apply(self, args):
        if self.arity >= 0 and len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} argument(s), "
                f"got {len(args)}"
            )
        if self.arity < 0 and len(args) == 0:
            raise TypeError(f"Invalid arguments: {self.name} expects at least 1 argument")
        raw = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects number arguments, "
                    f"got {type_name(arg)}"
                )
            raw.append(arg.value)
        return Number(self.fn(*raw))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


def type_name(value):
    """Return a human-readable type name for a runtime value."""
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    return type(value).__name__


def require_value(value, expr):
    """Raise NameError if an evaluated value is None (undefined name)."""
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"Undefined name: '{expr.string}'")
        raise NameError("Undefined name")
    return value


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
    """A variable or built-in name. Evaluates to None if not bound."""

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
        fn = require_value(self.operator.eval(env), self.operator)
        args = [require_value(op.eval(env), op) for op in self.operands]
        if not isinstance(fn, (LambdaFunction, PrimitiveFunction)):
            raise TypeError(f"Invalid arguments: {type_name(fn)} is not callable")
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda parameters: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _checked_div(a, b):
    """Division: exact integer quotients stay integers, otherwise float."""
    if isinstance(a, int) and isinstance(b, int) and not isinstance(a, bool) \
            and not isinstance(b, bool) and b != 0 and a % b == 0:
        return a // b
    return a / b


def _checked_pow(base, exponent):
    result = base ** exponent
    if isinstance(result, complex):
        raise ValueError("result is not a real number")
    return result


def _checked_sqrt(x):
    if x < 0:
        raise ValueError("sqrt of a negative number")
    return math.sqrt(x)


def _checked_log(x):
    if x <= 0:
        raise ValueError("log of a non-positive number")
    return math.log(x)


_PRIMITIVE_SPECS = (
    # Short named arithmetic functions
    ("add", 2, operator.add),
    ("sub", 2, operator.sub),
    ("mul", 2, operator.mul),
    ("div", 2, _checked_div),
    ("floordiv", 2, operator.floordiv),
    ("mod", 2, operator.mod),
    ("pow", 2, _checked_pow),
    # Word-form aliases
    ("plus", 2, operator.add),
    ("addition", 2, operator.add),
    ("subtract", 2, operator.sub),
    ("minus", 2, operator.sub),
    ("subtraction", 2, operator.sub),
    ("multiply", 2, operator.mul),
    ("multiplication", 2, operator.mul),
    ("times", 2, operator.mul),
    ("divide", 2, _checked_div),
    ("division", 2, _checked_div),
    ("integer_division", 2, operator.floordiv),
    ("quotient", 2, operator.floordiv),
    ("modulo", 2, operator.mod),
    ("remainder", 2, operator.mod),
    ("power", 2, _checked_pow),
    # Operator-symbol aliases
    ("+", 2, operator.add),
    ("-", 2, operator.sub),
    ("*", 2, operator.mul),
    ("/", 2, _checked_div),
    ("//", 2, operator.floordiv),
    ("%", 2, operator.mod),
    ("**", 2, _checked_pow),
    # Unary and extremum functions
    ("neg", 1, operator.neg),
    ("abs", 1, abs),
    ("max", -1, max),
    ("min", -1, min),
    # Conversions and rounding
    ("round", 1, round),
    ("floor", 1, math.floor),
    ("ceil", 1, math.ceil),
    ("int", 1, int),
    ("float", 1, float),
    # Other math
    ("sqrt", 1, _checked_sqrt),
    ("exp", 1, math.exp),
    ("log", 1, _checked_log),
    ("sin", 1, math.sin),
    ("cos", 1, math.cos),
)

global_env = {
    name: PrimitiveFunction(name, fn, arity)
    for name, arity, fn in _PRIMITIVE_SPECS
}
global_env["pi"] = Number(math.pi)
global_env["e"] = Number(math.e)
