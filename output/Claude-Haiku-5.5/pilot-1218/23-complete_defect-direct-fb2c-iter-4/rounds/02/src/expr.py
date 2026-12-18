"""Expression tree, values, and evaluator for PyCombinator."""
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


def _check_numbers(name, args):
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: {name} expects numbers, "
                f"got {type(arg).__name__}"
            )


class PrimitiveProc(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args=0, max_args=None):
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
                f"argument(s), got {n}"
            )
        _check_numbers(self.name, args)
        return Number(self.fn(*[arg.value for arg in args]))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProc({self.name!r})"


class LambdaProc(Value):
    """A user-defined function closing over its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        new_env = self.env.copy()
        for name, value in zip(self.parameters, args):
            new_env[name] = value
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProc({self.parameters!r}, {self.body!r})"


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
    """A variable or built-in function reference."""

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
        if isinstance(func, (PrimitiveProc, LambdaProc)):
            return func.apply(args)
        raise TypeError(f"'{func}' is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProc(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _add(*xs):
    return sum(xs)


def _mul(*xs):
    return functools.reduce(operator.mul, xs, 1)


def _sub(first, *rest):
    return functools.reduce(operator.sub, rest, first)


def _truediv(first, *rest):
    return functools.reduce(operator.truediv, rest, first)


def _floordiv(a, b):
    return a // b


def _mod(a, b):
    return a % b


def _pow(a, b):
    return a ** b


def _int(x):
    return int(x)


def _float(x):
    return float(x)


global_env = {
    'add': PrimitiveProc('add', _add, 0, None),
    'sub': PrimitiveProc('sub', _sub, 1, None),
    'mul': PrimitiveProc('mul', _mul, 0, None),
    'truediv': PrimitiveProc('truediv', _truediv, 1, None),
    'floordiv': PrimitiveProc('floordiv', _floordiv, 2, 2),
    'mod': PrimitiveProc('mod', _mod, 2, 2),
    'pow': PrimitiveProc('pow', _pow, 2, 2),
    'abs': PrimitiveProc('abs', abs, 1, 1),
    'max': PrimitiveProc('max', max, 1, None),
    'min': PrimitiveProc('min', min, 1, None),
    'int': PrimitiveProc('int', _int, 1, 1),
    'float': PrimitiveProc('float', _float, 1, 1),
}
