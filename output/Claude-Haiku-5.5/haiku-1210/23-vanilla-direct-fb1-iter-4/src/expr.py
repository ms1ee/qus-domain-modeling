"""Expression AST nodes, runtime values, and the evaluator."""

import math


class Value:
    """Base class for runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaFunction(Value):
    """A user-defined function with a captured environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"{self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments for '{self.name}': expected {expected} argument(s), got {n}"
            )
        for a in args:
            if not isinstance(a, Number) or isinstance(a.value, bool):
                raise TypeError(
                    f"Invalid arguments for '{self.name}': numeric arguments required"
                )
        result = self.fn(*[a.value for a in args])
        if isinstance(result, complex):
            raise ValueError(f"math domain error in '{self.name}'")
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


def apply_value(f, args):
    """Apply a function value to a list of argument values."""
    if isinstance(f, PrimitiveFunction):
        return f.apply(args)
    if isinstance(f, LambdaFunction):
        if len(args) != len(f.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(f.parameters)} argument(s), got {len(args)}"
            )
        env = f.env.copy()
        env.update(zip(f.parameters, args))
        return evaluate(f.body, env)
    raise TypeError(f"Invalid arguments: {f} is not a function")


def evaluate(expr, env):
    """Evaluate an expression, raising NameError if it refers to an undefined name."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("name is not defined")
    return value


class Expr:
    """Base class for expression nodes."""

    def eval(self, env):
        raise NotImplementedError


class Literal(Expr):
    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = operands

    def eval(self, env):
        f = evaluate(self.operator, env)
        args = [evaluate(o, env) for o in self.operands]
        return apply_value(f, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


_PRIMITIVE_SPECS = [
    ("add", lambda *xs: sum(xs), 0, None),
    ("sub", lambda a, b: a - b, 2, 2),
    ("mul", lambda *xs: math.prod(xs), 0, None),
    ("truediv", lambda a, b: a / b, 2, 2),
    ("floordiv", lambda a, b: a // b, 2, 2),
    ("mod", lambda a, b: a % b, 2, 2),
    ("pow", lambda a, b: a ** b, 2, 2),
    ("abs", lambda a: abs(a), 1, 1),
    ("max", lambda *xs: max(xs), 1, None),
    ("min", lambda *xs: min(xs), 1, None),
    ("int", lambda a: int(a), 1, 1),
    ("float", lambda a: float(a), 1, 1),
]

global_env = {}
for _name, _fn, _lo, _hi in _PRIMITIVE_SPECS:
    global_env[_name] = PrimitiveFunction(_name, _fn, _lo, _hi)
