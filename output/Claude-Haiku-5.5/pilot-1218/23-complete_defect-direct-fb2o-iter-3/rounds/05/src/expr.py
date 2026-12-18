"""Abstract syntax tree, runtime values and evaluator for PyCombinator."""

import math


def _require(expr, value):
    """Ensure an evaluated expression produced a value; raise NameError otherwise."""
    if value is None:
        if isinstance(expr, Name):
            raise NameError(
                f"undefined variable '{expr.string}' (name '{expr.string}' is not defined)")
        raise NameError("undefined variable: expression has no value")
    return value


def evaluate_expr(expr, env):
    """Evaluate an expression in an environment, raising on failure."""
    return _require(expr, expr.eval(env))


# ---------------------------------------------------------------------------
# Runtime values
# ---------------------------------------------------------------------------

class Value:
    """Base class of all runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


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
                expected = f"exactly {self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: {self.name} expects {expected} "
                f"argument(s), got {n}")
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: type mismatch, {self.name} expects numbers, "
                    f"got {type(arg).__name__}")
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"


class LambdaFunction(Value):
    """A user-defined function with a closure over its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} "
                f"argument(s), got {len(args)}")
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        result = self.body.eval(new_env)
        return _require(self.body, result)

    def __str__(self):
        head = "lambda"
        if self.parameters:
            head += " " + ", ".join(self.parameters)
        return f"({head}: ...)"


# ---------------------------------------------------------------------------
# Expressions (AST nodes)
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
    """A variable or function name."""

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
        func = _require(self.operator, self.operator.eval(env))
        args = [_require(op, op.eval(env)) for op in self.operands]
        if isinstance(func, (PrimitiveFunction, LambdaFunction)):
            return func.apply(args)
        raise TypeError(
            f"Invalid arguments: type mismatch, {func} is not callable "
            f"(type {type(func).__name__})")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(list(self.parameters), self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in environment
# ---------------------------------------------------------------------------

def _add(*xs):
    return sum(xs)


def _mul(*xs):
    return math.prod(xs)


global_env = {
    'add': PrimitiveFunction('add', _add, 0, None),
    'sub': PrimitiveFunction('sub', lambda a, b: a - b, 2, 2),
    'mul': PrimitiveFunction('mul', _mul, 0, None),
    'truediv': PrimitiveFunction('truediv', lambda a, b: a / b, 2, 2),
    'floordiv': PrimitiveFunction('floordiv', lambda a, b: a // b, 2, 2),
    'mod': PrimitiveFunction('mod', lambda a, b: a % b, 2, 2),
    'pow': PrimitiveFunction('pow', lambda a, b: a ** b, 2, 2),
    'abs': PrimitiveFunction('abs', abs, 1, 1),
    'max': PrimitiveFunction('max', max, 1, None),
    'min': PrimitiveFunction('min', min, 1, None),
    'int': PrimitiveFunction('int', lambda a: int(a), 1, 1),
    'float': PrimitiveFunction('float', lambda a: float(a), 1, 1),
}
