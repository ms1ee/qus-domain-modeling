"""Abstract syntax tree nodes, values and evaluation for PyCombinator."""

import operator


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


class PrimitiveProcedure(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def _expected(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.min_args == self.max_args:
            return f"{self.min_args}"
        return f"{self.min_args} to {self.max_args}"

    def apply(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self._expected()} "
                f"argument(s), got {n}")
        values = []
        for a in args:
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} requires number arguments, got {a}")
            values.append(a.value)
        return Number(self.fn(*values))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Value):
    """A user-defined function with a captured environment (closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}")
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class of all expression nodes."""

    def eval(self, env):
        raise NotImplementedError

    def undefined_names(self, env):
        return []


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A variable reference."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def undefined_names(self, env):
        return [] if self.string in env else [self.string]

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = operands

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
        if isinstance(fn, (PrimitiveProcedure, LambdaProcedure)):
            return fn.apply(args)
        raise TypeError(f"Invalid arguments: {fn} is not callable")

    def undefined_names(self, env):
        names = list(self.operator.undefined_names(env))
        for operand in self.operands:
            names.extend(operand.undefined_names(env))
        return names

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(list(self.parameters), self.body, env.copy())

    def undefined_names(self, env):
        new_env = dict(env)
        for p in self.parameters:
            new_env[p] = None
        return self.body.undefined_names(new_env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


_PRIMITIVES = [
    ("add", operator.add, 2, 2),
    ("sub", operator.sub, 2, 2),
    ("mul", operator.mul, 2, 2),
    ("truediv", operator.truediv, 2, 2),
    ("floordiv", operator.floordiv, 2, 2),
    ("mod", operator.mod, 2, 2),
    ("pow", operator.pow, 2, 2),
    ("abs", abs, 1, 1),
    ("max", _max, 1, None),
    ("min", _min, 1, None),
    ("int", int, 1, 1),
    ("float", float, 1, 1),
]

global_env = {
    name: PrimitiveProcedure(name, fn, lo, hi)
    for name, fn, lo, hi in _PRIMITIVES
}
