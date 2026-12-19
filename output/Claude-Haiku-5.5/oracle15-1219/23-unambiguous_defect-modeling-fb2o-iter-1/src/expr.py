"""Expression tree, runtime values, and evaluation for PyCombinator."""

import math
import operator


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


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    return type(value).__name__


class LambdaFunction(Value):
    """A user-defined function with a closure over its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def call(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        return self.body.eval(frame)

    def __str__(self):
        return "<lambda " + ", ".join(self.parameters) + ">"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity is the required number of arguments, or None for a variadic
    function whose fn performs its own argument count checks.
    """

    def __init__(self, name, fn, arity):
        self.name = name
        self.fn = fn
        self.arity = arity

    def call(self, args):
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for '{self.name}': expected number, "
                    f"got {_type_name(arg)}"
                )
        if self.arity is not None and len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments for '{self.name}': expected {self.arity} "
                f"argument(s), got {len(args)}"
            )
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<built-in {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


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
    """A variable or built-in function name. Evaluates to None if undefined."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call. Evaluates to None if any sub-expression is undefined."""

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
        if isinstance(fn, (LambdaFunction, PrimitiveFunction)):
            return fn.call(args)
        raise TypeError(f"Invalid operator: {_type_name(fn)} is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """An anonymous function definition; evaluates to a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _check_args(name, xs, minimum):
    if len(xs) < minimum:
        raise TypeError(
            f"Invalid arguments for '{name}': at least {minimum} argument(s) required"
        )


def _add(*xs):
    return sum(xs)


def _sub(*xs):
    _check_args("-", xs, 1)
    if len(xs) == 1:
        return -xs[0]
    return xs[0] - sum(xs[1:])


def _mul(*xs):
    result = 1
    for x in xs:
        result *= x
    return result


def _true_div(a, b):
    return a / b


def _div(*xs):
    _check_args("/", xs, 1)
    if len(xs) == 1:
        return _true_div(1, xs[0])
    result = xs[0]
    for x in xs[1:]:
        result = _true_div(result, x)
    return result


def _floordiv(a, b):
    return a // b


def _mod(a, b):
    return a % b


def _pow(a, b):
    result = a ** b
    if isinstance(result, complex):
        raise ValueError("result is not a real number")
    return result


def _max(*xs):
    _check_args("max", xs, 1)
    return max(xs)


def _min(*xs):
    _check_args("min", xs, 1)
    return min(xs)


_ADD = PrimitiveFunction("add", _add, None)
_SUB = PrimitiveFunction("sub", _sub, None)
_MUL = PrimitiveFunction("mul", _mul, None)
_DIV = PrimitiveFunction("div", _div, None)
_FLOORDIV = PrimitiveFunction("floordiv", _floordiv, 2)
_MOD = PrimitiveFunction("mod", _mod, 2)
_POW = PrimitiveFunction("pow", _pow, 2)


global_env = {
    "+": _ADD,
    "-": _SUB,
    "*": _MUL,
    "/": _DIV,
    "//": _FLOORDIV,
    "%": _MOD,
    "**": _POW,
    "add": _ADD,
    "plus": _ADD,
    "addition": _ADD,
    "sum": _ADD,
    "sub": _SUB,
    "subtract": _SUB,
    "subtraction": _SUB,
    "minus": _SUB,
    "mul": _MUL,
    "mult": _MUL,
    "multiply": _MUL,
    "multiplication": _MUL,
    "times": _MUL,
    "product": _MUL,
    "prod": _MUL,
    "div": _DIV,
    "divide": _DIV,
    "division": _DIV,
    "floordiv": _FLOORDIV,
    "quotient": _FLOORDIV,
    "mod": _MOD,
    "modulo": _MOD,
    "pow": _POW,
    "expt": _POW,
    "neg": PrimitiveFunction("neg", lambda a: -a, 1),
    "abs": PrimitiveFunction("abs", lambda a: abs(a), 1),
    "max": PrimitiveFunction("max", _max, None),
    "min": PrimitiveFunction("min", _min, None),
    "round": PrimitiveFunction("round", lambda a: round(a), 1),
    "int": PrimitiveFunction("int", lambda a: int(a), 1),
    "float": PrimitiveFunction("float", lambda a: float(a), 1),
}
