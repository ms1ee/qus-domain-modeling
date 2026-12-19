"""Runtime values, expression nodes, built-in functions and evaluation."""

import math


def _check_defined(value, expr):
    """Raise NameError if an evaluated value is None (undefined name)."""
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("undefined name")
    return value


class Value:
    """Base class for all runtime values."""

    type_name = "value"


class Number(Value):
    """A numeric value."""

    type_name = "number"

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity: exact number of arguments, or None for variadic functions
    min_args: minimum number of arguments for variadic functions
    """

    type_name = "primitive"

    def __init__(self, name, fn, arity=None, min_args=0):
        self.name = name
        self.fn = fn
        self.arity = arity
        self.min_args = min_args

    def apply(self, args):
        count = len(args)
        if self.arity is not None and count != self.arity:
            raise TypeError(
                f"Invalid arguments to '{self.name}': "
                f"expected {self.arity} argument(s), got {count}")
        if count < self.min_args:
            raise TypeError(
                f"Invalid arguments to '{self.name}': "
                f"expected at least {self.min_args} argument(s), got {count}")
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments to '{self.name}': "
                    f"expected numbers, got {arg.type_name}")
        return Number(self.fn(*[arg.value for arg in args]))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, arity={self.arity!r})"


class LambdaFunction(Value):
    """A user-defined function closing over the environment it was created in."""

    type_name = "lambda"

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env
        self.arity = len(self.parameters)

    def apply(self, args):
        if len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: expected {self.arity} argument(s), "
                f"got {len(args)}")
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        result = self.body.eval(frame)
        return _check_defined(result, self.body)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class for expression nodes."""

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
    """A reference to a named value. Evaluates to None if undefined."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call such as f(a, b)."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        func = _check_defined(self.operator.eval(env), self.operator)
        args = []
        for operand in self.operands:
            args.append(_check_defined(operand.eval(env), operand))
        if not isinstance(func, (PrimitiveFunction, LambdaFunction)):
            raise TypeError(f"'{func}' is not a function")
        return func.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda p1, p2: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _power(a, b):
    result = a ** b
    if isinstance(result, complex):
        raise ValueError("math domain error")
    return result


def _subtract(a, *rest):
    if not rest:
        return -a
    result = a
    for value in rest:
        result -= value
    return result


def _maximum(*xs):
    return max(xs)


def _minimum(*xs):
    return min(xs)


def _sum(*xs):
    total = 0
    for x in xs:
        total += x
    return total


def _product(*xs):
    result = 1
    for x in xs:
        result *= x
    return result


def _divide(a, b):
    return a / b


def _floor_divide(a, b):
    return a // b


def _modulo(a, b):
    return a % b


def _negate(a):
    return -a


def _sub2(a, b):
    return a - b


# Each entry: (fn, arity, min_args, names)
_OPERATIONS = [
    (_sum, None, 0, ["+", "add", "plus", "sum"]),
    (_subtract, None, 1, ["-", "sub", "subtract", "minus"]),
    (_product, None, 0, ["*", "mul", "times", "multiply", "product"]),
    (_divide, 2, 0, ["/", "div", "divide", "truediv"]),
    (_floor_divide, 2, 0, ["//", "floordiv", "quotient", "idiv"]),
    (_modulo, 2, 0, ["%", "mod", "modulo", "remainder", "rem"]),
    (_power, 2, 0, ["**", "pow", "power", "expt"]),
    (_negate, 1, 0, ["neg", "negate"]),
    (abs, 1, 0, ["abs"]),
    (_maximum, None, 1, ["max"]),
    (_minimum, None, 1, ["min"]),
    (math.floor, 1, 0, ["floor"]),
    (math.ceil, 1, 0, ["ceil"]),
    (round, 1, 0, ["round"]),
    (math.sqrt, 1, 0, ["sqrt"]),
    (int, 1, 0, ["int"]),
    (float, 1, 0, ["float"]),
]

_BUILTINS = []
for _fn, _arity, _min_args, _names in _OPERATIONS:
    for _name in _names:
        _BUILTINS.append(PrimitiveFunction(_name, _fn, _arity, _min_args))

global_env = {func.name: func for func in _BUILTINS}
