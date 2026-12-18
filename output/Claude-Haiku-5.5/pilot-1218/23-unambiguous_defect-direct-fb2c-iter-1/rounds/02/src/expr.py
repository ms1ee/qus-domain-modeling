"""Expression classes, runtime values, evaluation and built-in functions."""

import functools
import operator as _op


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


class PrimitiveProcedure(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def apply(self, args):
        return self.fn(args)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Value):
    """A user-defined function closure."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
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
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class for expressions."""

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
    """A variable or function name. Returns None if the name is undefined."""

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
        fn = self.operator.eval(env)
        if fn is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if not isinstance(fn, (PrimitiveProcedure, LambdaProcedure)):
            raise TypeError(f"Invalid arguments: {fn} is not a function")
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(list(self.parameters), self.body, env.copy())

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (PrimitiveProcedure, LambdaProcedure)):
        return "function"
    return type(value).__name__


def _check_args(name, args, min_args, max_args):
    count = len(args)
    if max_args is None:
        expected = f"at least {min_args}"
        ok = count >= min_args
    elif min_args == max_args:
        expected = f"exactly {min_args}"
        ok = count == min_args
    else:
        expected = f"between {min_args} and {max_args}"
        ok = min_args <= count <= max_args
    if not ok:
        raise TypeError(
            f"Invalid arguments: '{name}' expects {expected} argument(s), got {count}"
        )
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: '{name}' expects number arguments, "
                f"got {_type_name(arg)}"
            )
    return [arg.value for arg in args]


def _numeric(name, min_args, max_args, compute):
    def apply(args):
        values = _check_args(name, args, min_args, max_args)
        return Number(compute(values))

    return PrimitiveProcedure(name, apply)


def _round(values):
    if len(values) == 1:
        return round(values[0])
    return round(values[0], int(values[1]))


def _sub(values):
    if len(values) == 1:
        return -values[0]
    return functools.reduce(_op.sub, values)


# (names, min args, max args, compute function)
_ARITHMETIC = [
    (("add", "+"), 0, None, lambda v: sum(v)),
    (("sub", "-"), 1, None, _sub),
    (("mul", "*"), 0, None, lambda v: functools.reduce(_op.mul, v, 1)),
    (("div", "/"), 2, 2, lambda v: v[0] / v[1]),
    (("floordiv", "//"), 2, 2, lambda v: v[0] // v[1]),
    (("mod", "%"), 2, 2, lambda v: v[0] % v[1]),
    (("pow", "**"), 2, 2, lambda v: v[0] ** v[1]),
    (("neg",), 1, 1, lambda v: -v[0]),
    (("abs",), 1, 1, lambda v: abs(v[0])),
    (("max",), 1, None, lambda v: max(v)),
    (("min",), 1, None, lambda v: min(v)),
    (("int",), 1, 1, lambda v: int(v[0])),
    (("float",), 1, 1, lambda v: float(v[0])),
    (("round",), 1, 2, _round),
]

global_env = {}
for _names, _lo, _hi, _fn in _ARITHMETIC:
    _prim = _numeric(_names[0], _lo, _hi, _fn)
    for _name in _names:
        global_env[_name] = _prim
