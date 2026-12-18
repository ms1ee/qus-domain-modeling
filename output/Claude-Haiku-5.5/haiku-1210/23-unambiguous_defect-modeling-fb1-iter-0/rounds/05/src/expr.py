"""Expression tree, values, and built-in functions for PyCombinator."""

import math


class Value:
    """Base class of all runtime values."""

    def type_name(self):
        return "value"

    def apply(self, args):
        raise TypeError(f"Invalid arguments: a {self.type_name()} value is not callable")


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def type_name(self):
        return "number"

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def type_name(self):
        return "function"

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), got {len(args)}"
            )
        env = self.env.copy()
        env.update(zip(self.parameters, args))
        return self.body.eval(env)


class PrimitiveFunction(Value):
    """A built-in function. arity None means variadic with at least min_args arguments."""

    def __init__(self, name, arity, function, min_args=1):
        self.name = name
        self.arity = arity
        self.function = function
        self.min_args = min_args

    def type_name(self):
        return "function"

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"

    def apply(self, args):
        if self.arity is None:
            if len(args) < self.min_args:
                raise TypeError(
                    f"Invalid arguments: {self.name} expects at least {self.min_args} argument(s)"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} argument(s), got {len(args)}"
            )
        return self.function(args)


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
    """A name reference; evaluates to None if the name is not bound."""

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

    def eval(self, env):
        function = self.operator.eval(env)
        if function is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        return function.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluates to a closure over the current environment."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(list(self.parameters), self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _numbers(name, args):
    """Check that all arguments are numbers and return their Python values."""
    values = []
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: {name} expects numbers, but got a {arg.type_name()}"
            )
        values.append(arg.value)
    return values


def _make_function(name, op):
    def function(args):
        return Number(op(*_numbers(name, args)))
    return function


def _add(*xs):
    return sum(xs)


def _sub(*xs):
    if len(xs) == 1:
        return -xs[0]
    result = xs[0]
    for x in xs[1:]:
        result -= x
    return result


def _mul(*xs):
    return math.prod(xs)


def _div(a, b):
    if b == 0:
        raise ZeroDivisionError("division by zero")
    return a / b


def _mod(a, b):
    if b == 0:
        raise ZeroDivisionError("modulo by zero")
    return a % b


def _pow(a, b):
    return math.pow(a, b)


def _neg(a):
    return -a


def _abs(a):
    return abs(a)


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


def _sqrt(a):
    return math.sqrt(a)


def _floor(a):
    return math.floor(a)


def _ceil(a):
    return math.ceil(a)


def _trunc(a):
    return math.trunc(a)


def _round(a):
    return round(a)


def _int(a):
    return int(a)


def _float(a):
    return float(a)


def _exp(a):
    return math.exp(a)


def _log(a):
    return math.log(a)


def _sin(a):
    return math.sin(a)


def _cos(a):
    return math.cos(a)


def _tan(a):
    return math.tan(a)


# (names, arity, operation, minimum argument count for variadic functions)
_BUILTINS = [
    (("+", "add"), None, _add, 0),
    (("-", "sub"), None, _sub, 1),
    (("*", "mul"), None, _mul, 0),
    (("/", "div"), 2, _div, 1),
    (("%", "mod"), 2, _mod, 1),
    (("pow",), 2, _pow, 1),
    (("neg",), 1, _neg, 1),
    (("abs",), 1, _abs, 1),
    (("max",), None, _max, 1),
    (("min",), None, _min, 1),
    (("sqrt",), 1, _sqrt, 1),
    (("floor",), 1, _floor, 1),
    (("ceil",), 1, _ceil, 1),
    (("trunc",), 1, _trunc, 1),
    (("round",), 1, _round, 1),
    (("int",), 1, _int, 1),
    (("float",), 1, _float, 1),
    (("exp",), 1, _exp, 1),
    (("log",), 1, _log, 1),
    (("sin",), 1, _sin, 1),
    (("cos",), 1, _cos, 1),
    (("tan",), 1, _tan, 1),
]

global_env = {}
for _names, _arity, _op, _min_args in _BUILTINS:
    for _name in _names:
        global_env[_name] = PrimitiveFunction(
            _name, _arity, _make_function(_name, _op), _min_args
        )
