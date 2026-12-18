"""Expressions, values, evaluation and built-in functions."""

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


class Procedure(Value):
    """Base class for callable values."""

    def apply(self, args):
        raise NotImplementedError


def _unwrap_number(a):
    """Return the Python number held by a Number or a raw int/float, else None."""
    if isinstance(a, Number):
        return a.value
    if isinstance(a, (int, float)) and not isinstance(a, bool):
        return a
    return None


class PrimitiveProcedure(Procedure):
    """A built-in function operating on numbers."""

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
                expected = f"{self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {expected} argument(s), got {n}"
            )
        values = []
        for a in args:
            v = _unwrap_number(a)
            if v is None:
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numeric arguments, "
                    f"got {type(a).__name__}"
                )
            values.append(v)
        return Number(self.fn(values))

    def __str__(self):
        return f"<primitive function {self.name}>"


class LambdaProcedure(Procedure):
    """A user-defined function closing over its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return evaluate_checked(self.body, new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"


def evaluate_checked(expr, env):
    """Evaluate an expression, raising NameError if it produces no value."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression did not produce a value")
    return value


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
        fn = evaluate_checked(self.operator, env)
        args = [evaluate_checked(e, env) for e in self.operands]
        if not isinstance(fn, Procedure):
            raise TypeError(f"'{fn}' is not a function")
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _add(vals):
    return sum(vals)


def _sub(vals):
    return vals[0] - vals[1]


def _mul(vals):
    return functools.reduce(operator.mul, vals, 1)


def _truediv(vals):
    return vals[0] / vals[1]


def _floordiv(vals):
    return vals[0] // vals[1]


def _mod(vals):
    return vals[0] % vals[1]


def _pow(vals):
    return vals[0] ** vals[1]


def _abs(vals):
    return abs(vals[0])


def _max(vals):
    return max(vals)


def _min(vals):
    return min(vals)


def _int(vals):
    return int(vals[0])


def _float(vals):
    return float(vals[0])


global_env = {
    'add': PrimitiveProcedure('add', _add, 0, None),
    'sub': PrimitiveProcedure('sub', _sub, 2, 2),
    'mul': PrimitiveProcedure('mul', _mul, 0, None),
    'truediv': PrimitiveProcedure('truediv', _truediv, 2, 2),
    'floordiv': PrimitiveProcedure('floordiv', _floordiv, 2, 2),
    'mod': PrimitiveProcedure('mod', _mod, 2, 2),
    'pow': PrimitiveProcedure('pow', _pow, 2, 2),
    'abs': PrimitiveProcedure('abs', _abs, 1, 1),
    'max': PrimitiveProcedure('max', _max, 1, None),
    'min': PrimitiveProcedure('min', _min, 1, None),
    'int': PrimitiveProcedure('int', _int, 1, 1),
    'float': PrimitiveProcedure('float', _float, 1, 1),
}
