"""Expression trees, runtime values, evaluation and built-in functions for PyCombinator."""

import functools
import math
import operator as _operator


# ---------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------

class Value:
    """Base class for all runtime values."""
    type_name = "value"


class Number(Value):
    """A numeric value."""
    type_name = "number"

    def __init__(self, value):
        self.value = value

    def __str__(self):
        value = self.value
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return str(value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""
    type_name = "primitive function"

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    @property
    def arity(self):
        """Exact number of arguments, or None when the function is variadic."""
        if self.max_args == self.min_args:
            return self.min_args
        return None

    def _expected_text(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.max_args == self.min_args:
            return str(self.min_args)
        return f"{self.min_args} to {self.max_args}"

    def apply(self, args):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {self._expected_text()} "
                f"argument(s), got {count}"
            )
        numbers = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numeric arguments, "
                    f"got {arg.type_name}"
                )
            numbers.append(arg.value)
        return Number(self.fn(*numbers))

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function with a captured environment (closure)."""
    type_name = "lambda function"

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    @property
    def arity(self):
        return len(self.parameters)

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        local_env = self.env.copy()
        local_env.update(zip(self.parameters, args))
        return self.body.eval(local_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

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
        fn = self.operator.eval(env)
        if fn is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if not isinstance(fn, (PrimitiveFunction, LambdaFunction)):
            raise TypeError(f"Invalid arguments: {fn} is not a function")
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """An anonymous function definition."""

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
    return sum(xs)


def _sub(first, *rest):
    if not rest:
        return -first
    result = first
    for x in rest:
        result -= x
    return result


def _mul(*xs):
    return functools.reduce(_operator.mul, xs, 1)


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


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


_BUILTIN_SPECS = [
    (("+", "add"), _add, 0, None),
    (("-", "sub"), _sub, 1, None),
    (("*", "mul"), _mul, 0, None),
    (("/", "div", "truediv"), _div, 2, 2),
    (("//", "floordiv"), _floordiv, 2, 2),
    (("%", "mod", "modulo"), _mod, 2, 2),
    (("**", "pow", "power", "expt"), _pow, 2, 2),
    (("neg", "negate"), _operator.neg, 1, 1),
    (("abs",), abs, 1, 1),
    (("max",), _max, 1, None),
    (("min",), _min, 1, None),
    (("floor",), math.floor, 1, 1),
    (("ceil",), math.ceil, 1, 1),
    (("round",), round, 1, 1),
    (("sqrt",), math.sqrt, 1, 1),
    (("int",), int, 1, 1),
    (("float",), float, 1, 1),
]

global_env = {}
for _names, _fn, _lo, _hi in _BUILTIN_SPECS:
    for _alias in _names:
        global_env[_alias] = PrimitiveFunction(_alias, _fn, _lo, _hi)
del _names, _fn, _lo, _hi, _alias
