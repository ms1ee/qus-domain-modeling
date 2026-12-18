"""Abstract syntax tree nodes, runtime values and the evaluator."""

import operator
from functools import reduce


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


class Procedure(Value):
    """Base class for callable values."""

    def apply(self, args):
        raise NotImplementedError


class PrimitiveProcedure(Procedure):
    """A built-in function implemented in Python.

    `fn` receives a list of Python numbers and returns a Python number.
    """

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"

    def _expected_text(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.max_args == self.min_args:
            return f"{self.min_args}"
        return f"{self.min_args} to {self.max_args}"

    def apply(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self._expected_text()} "
                f"argument(s), got {n}"
            )
        bad = [a for a in args if not isinstance(a, Number)]
        if bad:
            names = ", ".join(type(a).__name__ for a in bad)
            raise TypeError(
                f"Invalid arguments: {self.name} requires numeric arguments, got {names}"
            )
        return Number(self.fn([a.value for a in args]))


class LambdaProcedure(Procedure):
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)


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
    """A variable or built-in function name."""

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
        func = self.operator.eval(env)
        if func is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if isinstance(func, Procedure):
            return func.apply(args)
        raise TypeError(f"Invalid arguments: {type(func).__name__} is not callable")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(list(self.parameters), self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _make_global_env():
    return {
        "add": PrimitiveProcedure("add", lambda xs: sum(xs), 1),
        "sub": PrimitiveProcedure("sub", lambda xs: xs[0] - xs[1], 2, 2),
        "mul": PrimitiveProcedure("mul", lambda xs: reduce(operator.mul, xs, 1), 1),
        "truediv": PrimitiveProcedure("truediv", lambda xs: xs[0] / xs[1], 2, 2),
        "floordiv": PrimitiveProcedure("floordiv", lambda xs: xs[0] // xs[1], 2, 2),
        "mod": PrimitiveProcedure("mod", lambda xs: xs[0] % xs[1], 2, 2),
        "pow": PrimitiveProcedure("pow", lambda xs: xs[0] ** xs[1], 2, 2),
        "abs": PrimitiveProcedure("abs", lambda xs: abs(xs[0]), 1, 1),
        "max": PrimitiveProcedure("max", lambda xs: max(xs), 1),
        "min": PrimitiveProcedure("min", lambda xs: min(xs), 1),
        "int": PrimitiveProcedure("int", lambda xs: int(xs[0]), 1, 1),
        "float": PrimitiveProcedure("float", lambda xs: float(xs[0]), 1, 1),
    }


global_env = _make_global_env()
