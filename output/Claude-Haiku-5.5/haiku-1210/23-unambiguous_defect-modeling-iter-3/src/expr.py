"""Abstract syntax tree expressions, runtime values, and built-in functions."""

import math


class Value:
    """Base class for all runtime values."""

    def type_name(self):
        return "value"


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
    """A user-defined function closing over its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def type_name(self):
        return "lambda function"

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        local_env = self.env.copy()
        local_env.update(zip(self.parameters, args))
        return eval_expr(self.body, local_env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, implementation, min_args, max_args=None):
        self.name = name
        self.implementation = implementation
        self.min_args = min_args
        self.max_args = max_args

    def type_name(self):
        return "primitive function"

    def _arity_text(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.min_args == self.max_args:
            return str(self.min_args)
        return f"{self.min_args} to {self.max_args}"

    def apply(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {self._arity_text()} "
                f"argument(s), got {n}"
            )
        numbers = []
        for i, arg in enumerate(args):
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numbers, "
                    f"but argument {i + 1} is a {arg.type_name()}"
                )
            numbers.append(arg.value)
        return Number(self.implementation(*numbers))

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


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
    """A variable or function name. Evaluates to None if undefined."""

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
        fn = eval_expr(self.operator, env)
        args = [eval_expr(operand, env) for operand in self.operands]
        if not isinstance(fn, (LambdaFunction, PrimitiveFunction)):
            raise TypeError(f"Invalid arguments: {fn.type_name()} '{fn}' is not a function")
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


def eval_expr(expr, env):
    """Evaluate an expression, raising NameError if it yields no value."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"undefined name '{expr.string}'")
        raise NameError("undefined value")
    return value


def _pow(a, b):
    result = a ** b
    if isinstance(result, complex):
        raise ValueError("math domain error: result is not a real number")
    return result


_BUILTIN_SPECS = [
    ("add", lambda *xs: sum(xs), 1, None),
    ("sub", lambda a, *rest: -a if not rest else a - sum(rest), 1, None),
    ("mul", lambda *xs: math.prod(xs), 1, None),
    ("div", lambda a, b: a / b, 2, 2),
    ("floordiv", lambda a, b: a // b, 2, 2),
    ("mod", lambda a, b: a % b, 2, 2),
    ("pow", _pow, 2, 2),
    ("neg", lambda a: -a, 1, 1),
    ("abs", abs, 1, 1),
    ("max", max, 1, None),
    ("min", min, 1, None),
    ("floor", math.floor, 1, 1),
    ("ceil", math.ceil, 1, 1),
    ("round", round, 1, 1),
    ("sqrt", math.sqrt, 1, 1),
    ("int", int, 1, 1),
    ("float", float, 1, 1),
]

global_env = {
    name: PrimitiveFunction(name, impl, min_args, max_args)
    for name, impl, min_args, max_args in _BUILTIN_SPECS
}
