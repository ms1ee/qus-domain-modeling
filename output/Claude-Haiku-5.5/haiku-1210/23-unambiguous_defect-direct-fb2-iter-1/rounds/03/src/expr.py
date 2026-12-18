"""Abstract syntax tree nodes, runtime values, built-in functions and evaluation."""

import math


class Expr:
    """Base class of all abstract syntax tree nodes."""

    def eval(self, env):
        raise NotImplementedError


class Value:
    """Base class of all runtime values."""


def _format_number(value):
    """Format a Python number for display."""
    if isinstance(value, float):
        if math.isfinite(value) and value.is_integer():
            return str(int(value))
        return repr(value)
    return str(value)


class Number(Value):
    """A numeric runtime value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return _format_number(self.value)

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


class Procedure(Value):
    """Base class of callable runtime values."""

    def apply(self, args):
        raise NotImplementedError


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, Procedure):
        return "function"
    return type(value).__name__


class PrimitiveProcedure(Procedure):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def _arity_text(self):
        if self.max_args is None:
            return f"at least {self.min_args} argument(s)"
        if self.min_args == self.max_args:
            return f"exactly {self.min_args} argument(s)"
        return f"{self.min_args} to {self.max_args} arguments"

    def apply(self, args):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            raise TypeError(
                f"Invalid arguments for '{self.name}': expected {self._arity_text()}, got {count}"
            )
        for index, arg in enumerate(args):
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for '{self.name}': argument {index + 1} must be "
                    f"a number, got {_type_name(arg)}"
                )
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Procedure):
    """A user-defined function created by a lambda expression (a closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        local_env = self.env.copy()
        local_env.update(zip(self.parameters, args))
        result = self.body.eval(local_env)
        if result is None:
            name = self.body.string if isinstance(self.body, Name) else "expression"
            raise NameError(f"name '{name}' is not defined")
        return result

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A reference to a name in the environment."""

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
        self.operands = operands

    @staticmethod
    def _eval_operand(expr, env):
        value = expr.eval(env)
        if value is None:
            if isinstance(expr, Name):
                raise NameError(f"name '{expr.string}' is not defined")
            raise NameError("expression could not be evaluated")
        return value

    def eval(self, env):
        operator = self._eval_operand(self.operator, env)
        args = [self._eval_operand(operand, env) for operand in self.operands]
        if not isinstance(operator, Procedure):
            raise TypeError(f"Type error: {_type_name(operator)} '{operator}' is not a function")
        return operator.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in functions
# ---------------------------------------------------------------------------

def _add(*xs):
    total = 0
    for x in xs:
        total += x
    return total


def _sub(*xs):
    if len(xs) == 1:
        return -xs[0]
    result = xs[0]
    for x in xs[1:]:
        result -= x
    return result


def _mul(*xs):
    product = 1
    for x in xs:
        product *= x
    return product


def _div(a, b):
    if b == 0:
        raise ZeroDivisionError("division by zero")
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


def _round(x, digits=None):
    if digits is None:
        return round(x)
    if not float(digits).is_integer():
        raise TypeError("Invalid arguments for 'round': digits must be an integer")
    return round(x, int(digits))


def _to_int(x):
    return int(x)


def _to_float(x):
    return float(x)


def _sqrt(x):
    if x < 0:
        raise ValueError("math domain error")
    return math.sqrt(x)


_PRIMITIVES = [
    ("+", _add, 0, None),
    ("-", _sub, 1, None),
    ("*", _mul, 0, None),
    ("/", _div, 2, 2),
    ("//", _floordiv, 2, 2),
    ("%", _mod, 2, 2),
    ("**", _pow, 2, 2),
    ("add", _add, 0, None),
    ("addition", _add, 0, None),
    ("sub", _sub, 1, None),
    ("subtract", _sub, 1, None),
    ("mul", _mul, 0, None),
    ("multiply", _mul, 0, None),
    ("div", _div, 2, 2),
    ("divide", _div, 2, 2),
    ("floordiv", _floordiv, 2, 2),
    ("mod", _mod, 2, 2),
    ("modulo", _mod, 2, 2),
    ("pow", _pow, 2, 2),
    ("power", _pow, 2, 2),
    ("neg", _neg, 1, 1),
    ("abs", abs, 1, 1),
    ("max", max, 1, None),
    ("min", min, 1, None),
    ("round", _round, 1, 2),
    ("floor", math.floor, 1, 1),
    ("ceil", math.ceil, 1, 1),
    ("int", _to_int, 1, 1),
    ("float", _to_float, 1, 1),
    ("sqrt", _sqrt, 1, 1),
]

global_env: dict = {
    _name: PrimitiveProcedure(_name, _fn, _min, _max)
    for _name, _fn, _min, _max in _PRIMITIVES
}
