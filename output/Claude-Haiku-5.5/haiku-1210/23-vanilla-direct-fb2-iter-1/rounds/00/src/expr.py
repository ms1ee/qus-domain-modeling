"""Expression classes, runtime values, and the global environment."""

import functools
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


class PrimitiveProcedure(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def apply(self, args):
        """Apply the primitive to a list of Values and return a Value."""
        raw = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for '{self.name}': "
                    f"expected numbers, got {type(arg).__name__}"
                )
            raw.append(arg.value)
        try:
            result = self.fn(*raw)
        except (TypeError, ValueError, OverflowError) as e:
            raise TypeError(f"Invalid arguments for '{self.name}': {e}") from e
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function closing over an environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        """Apply the function to a list of Values and return a Value."""
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        return self.body.eval(frame)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class for abstract syntax tree nodes."""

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
    """A reference to a variable or built-in function."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        """Return the bound value, or None if the name is undefined."""
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        """Evaluate the call, returning a Value or None on failure."""
        proc = self.operator.eval(env)
        if proc is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if not isinstance(proc, (PrimitiveProcedure, LambdaFunction)):
            raise TypeError(f"'{proc}' is not a function")
        return proc.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _add(*args):
    return functools.reduce(operator.add, args)


def _mul(*args):
    return functools.reduce(operator.mul, args)


_PRIMITIVES = {
    "add": _add,
    "sub": operator.sub,
    "mul": _mul,
    "truediv": operator.truediv,
    "floordiv": operator.floordiv,
    "mod": operator.mod,
    "pow": operator.pow,
    "abs": abs,
    "max": max,
    "min": min,
    "int": int,
    "float": float,
}

global_env = {name: PrimitiveProcedure(name, fn) for name, fn in _PRIMITIVES.items()}
