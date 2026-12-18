"""Expression AST nodes, runtime values, and built-in functions."""

import math


class Value:
    """Base class of all runtime values."""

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

    def __eq__(self, other):
        if isinstance(other, Number):
            return self.value == other.value
        if isinstance(other, (int, float)) and not isinstance(other, bool):
            return self.value == other
        return NotImplemented

    def __hash__(self):
        return hash(self.value)


class Procedure(Value):
    """Base class of callable values."""

    type_name = "function"

    def apply(self, args):
        raise NotImplementedError


class PrimitiveFunction(Procedure):
    """A built-in function implemented in Python.

    The wrapped Python function receives plain Python numbers and returns a
    plain Python number, which is wrapped in a Number.
    """

    type_name = "built-in function"

    def __init__(self, name, fn, min_args=0, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def _arity_text(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.min_args == self.max_args:
            return f"exactly {self.min_args}"
        return f"{self.min_args} to {self.max_args}"

    def apply(self, args):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            raise TypeError(
                f"Invalid arguments for '{self.name}': expected "
                f"{self._arity_text()} argument(s), got {count}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for '{self.name}': expected numbers, "
                    f"got {getattr(arg, 'type_name', type(arg).__name__)}"
                )
        try:
            result = self.fn(*[arg.value for arg in args])
        except TypeError as exc:
            raise TypeError(f"Invalid arguments for '{self.name}': {exc}") from exc
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Procedure):
    """A user-defined function closing over its defining environment."""

    type_name = "lambda function"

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
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return evaluate_expr(self.body, new_env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class of all abstract syntax tree nodes."""

    def eval(self, env):
        raise NotImplementedError

    def __eq__(self, other):
        return isinstance(other, Expr) and repr(self) == repr(other)

    def __hash__(self):
        return hash(repr(self))


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A variable or function name. eval returns None if it is not in env."""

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
        fn = evaluate_expr(self.operator, env)
        args = [evaluate_expr(operand, env) for operand in self.operands]
        if not isinstance(fn, Procedure):
            raise TypeError(
                f"'{fn}' is not a function (it is a {fn.type_name})"
            )
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def evaluate_expr(expr, env):
    """Evaluate an expression, raising NameError for undefined names."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression has no value")
    return value


def _sub(*xs):
    if len(xs) == 1:
        return -xs[0]
    result = xs[0]
    for x in xs[1:]:
        result -= x
    return result


def _div(a, b):
    """True division; exact integer quotients are returned as ints."""
    if isinstance(a, int) and isinstance(b, int) and a % b == 0:
        return a // b
    return a / b


def _pow(a, b):
    result = a ** b
    if isinstance(result, complex):
        raise ValueError("math domain error")
    return result


def _sqrt(x):
    return math.sqrt(x)


_BUILTINS = [
    PrimitiveFunction("add", lambda *xs: sum(xs), 0, None),
    PrimitiveFunction("mul", lambda *xs: math.prod(xs), 0, None),
    PrimitiveFunction("sub", _sub, 1, None),
    PrimitiveFunction("div", _div, 2, 2),
    PrimitiveFunction("floordiv", lambda a, b: a // b, 2, 2),
    PrimitiveFunction("mod", lambda a, b: a % b, 2, 2),
    PrimitiveFunction("pow", _pow, 2, 2),
    PrimitiveFunction("abs", lambda x: abs(x), 1, 1),
    PrimitiveFunction("max", lambda *xs: max(xs), 1, None),
    PrimitiveFunction("min", lambda *xs: min(xs), 1, None),
    PrimitiveFunction("floor", lambda x: math.floor(x), 1, 1),
    PrimitiveFunction("ceil", lambda x: math.ceil(x), 1, 1),
    PrimitiveFunction("round", lambda x, n=None: round(x) if n is None else round(x, n), 1, 2),
    PrimitiveFunction("int", lambda x: int(x), 1, 1),
    PrimitiveFunction("float", lambda x: float(x), 1, 1),
    PrimitiveFunction("sqrt", _sqrt, 1, 1),
]

global_env = {primitive.name: primitive for primitive in _BUILTINS}

# Operator names used by infix/prefix operator expressions, e.g. `1 + 2`
# calls the built-in '+', which behaves exactly like 'add'.
_OPERATOR_ALIASES = {
    "+": "add",
    "-": "sub",
    "*": "mul",
    "/": "div",
    "%": "mod",
    "//": "floordiv",
    "**": "pow",
}
for _op, _name in _OPERATOR_ALIASES.items():
    _target = global_env[_name]
    global_env[_op] = PrimitiveFunction(_op, _target.fn, _target.min_args, _target.max_args)
