"""Expression tree (AST) nodes, runtime values and the evaluator."""

import functools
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


class LambdaFunction(Value):
    """A user-defined function created by a lambda expression.
    `env` is the environment captured at creation time (closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args, caller_env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}")
        # Dynamic scoping: start from the caller's environment, then apply
        # the captured closure environment, then bind the parameters.
        new_env = caller_env.copy()
        new_env.update(self.env)
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    return "function"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.
    `function` receives a list of plain Python numbers and returns a number."""

    def __init__(self, name, function, min_args, max_args=None):
        self.name = name
        self.function = function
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
                f"Invalid arguments: {self.name} expects {expected} "
                f"argument(s), got {n}")
        values = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} requires numbers, "
                    f"got {_type_name(arg)}")
            values.append(arg.value)
        result = self.function(values)
        if isinstance(result, complex):
            raise ValueError(f"{self.name} produced a non-real result")
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class Expr:
    """Base class of all expression nodes."""

    def eval(self, env):
        raise NotImplementedError

    def undefined_names(self, env, bound=frozenset()):
        return []


class Literal(Expr):
    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def undefined_names(self, env, bound=frozenset()):
        return []

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def undefined_names(self, env, bound=frozenset()):
        if self.string in env or self.string in bound:
            return []
        return [self.string]

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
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
        if isinstance(fn, PrimitiveFunction):
            return fn.apply(args)
        if isinstance(fn, LambdaFunction):
            return fn.apply(args, env)
        raise TypeError(f"Invalid arguments: {fn} is not a function")

    def undefined_names(self, env, bound=frozenset()):
        names = list(self.operator.undefined_names(env, bound))
        for operand in self.operands:
            names.extend(operand.undefined_names(env, bound))
        return names

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, dict(env))

    def undefined_names(self, env, bound=frozenset()):
        return self.body.undefined_names(env, bound | frozenset(self.parameters))

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _fold(op):
    return lambda values: functools.reduce(op, values)


def _sub(values):
    if len(values) == 1:
        return -values[0]
    return functools.reduce(operator.sub, values)


def _fixed(op):
    return lambda values: op(values[0], values[1])


def _pow(values):
    return values[0] ** values[1]


def _unary(fn):
    return lambda values: fn(values[0])


def _build_global_env():
    primitives = [
        PrimitiveFunction("add", _fold(operator.add), 1),
        PrimitiveFunction("sub", _sub, 1, None),
        PrimitiveFunction("mul", _fold(operator.mul), 1),
        PrimitiveFunction("truediv", _fixed(operator.truediv), 2, 2),
        PrimitiveFunction("floordiv", _fixed(operator.floordiv), 2, 2),
        PrimitiveFunction("mod", _fixed(operator.mod), 2, 2),
        PrimitiveFunction("pow", _pow, 2, 2),
        PrimitiveFunction("abs", _unary(abs), 1, 1),
        PrimitiveFunction("max", lambda values: max(values), 1),
        PrimitiveFunction("min", lambda values: min(values), 1),
        PrimitiveFunction("int", _unary(int), 1, 1),
        PrimitiveFunction("float", _unary(float), 1, 1),
    ]
    return {p.name: p for p in primitives}


global_env = _build_global_env()
