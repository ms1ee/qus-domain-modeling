"""Abstract syntax tree nodes, runtime values and built-in functions."""

import math


# ---------------------------------------------------------------------------
# Values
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


class Procedure(Value):
    """Base class of callable values."""

    def apply(self, args):
        raise NotImplementedError


class PrimitiveProcedure(Procedure):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def _arity_text(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.min_args == self.max_args:
            return str(self.min_args)
        return f"{self.min_args} to {self.max_args}"

    def apply(self, args):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {self._arity_text()} "
                f"argument(s), got {count}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numeric arguments, got {arg}"
                )
        return Number(self.fn(*(arg.value for arg in args)))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Procedure):
    """A user-defined function closing over the environment it was created in."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        frame = dict(self.env)  # environment copying
        frame.update(zip(self.parameters, args))  # environment updating
        return self.body.eval(frame)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

class Expr:
    """Base class of abstract syntax tree nodes."""

    def eval(self, env):
        """Evaluate in env, returning a Value, or None if a name is undefined."""
        raise NotImplementedError

    def unbound(self, env, bound=frozenset()):
        """Return the list of names used here that are neither in env nor bound."""
        raise NotImplementedError


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def unbound(self, env, bound=frozenset()):
        return []

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A reference to a variable or built-in function."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def unbound(self, env, bound=frozenset()):
        if self.string in env or self.string in bound:
            return []
        return [self.string]

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        proc = self.operator.eval(env)
        if proc is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if not isinstance(proc, Procedure):
            raise TypeError(f"Invalid arguments: {proc} is not a function and cannot be called")
        return proc.apply(args)

    def unbound(self, env, bound=frozenset()):
        names = self.operator.unbound(env, bound)
        for operand in self.operands:
            names.extend(operand.unbound(env, bound))
        return names

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, dict(env))

    def unbound(self, env, bound=frozenset()):
        return self.body.unbound(env, frozenset(bound) | set(self.parameters))

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in functions
# ---------------------------------------------------------------------------

def _add(*xs):
    total = 0
    for x in xs:
        total += x
    return total


def _mul(*xs):
    product = 1
    for x in xs:
        product *= x
    return product


def _sub(first, *rest):
    if not rest:
        return -first
    result = first
    for x in rest:
        result -= x
    return result


def _div(a, b):
    return a / b


def _mod(a, b):
    return a % b


def _pow(a, b):
    return a ** b


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


def _round(x, digits=None):
    if digits is None:
        return round(x)
    return round(x, digits)


def _log(x, base=None):
    if base is None:
        return math.log(x)
    return math.log(x, base)


_BUILTINS = [
    # arithmetic
    ("add", _add, 0, None),
    ("mul", _mul, 0, None),
    ("sub", _sub, 1, None),
    ("div", _div, 2, 2),
    ("mod", _mod, 2, 2),
    ("pow", _pow, 2, 2),
    ("neg", lambda x: -x, 1, 1),
    ("abs", abs, 1, 1),
    ("fabs", math.fabs, 1, 1),
    # extremum
    ("max", _max, 1, None),
    ("min", _min, 1, None),
    # rounding and conversion
    ("floor", math.floor, 1, 1),
    ("ceil", math.ceil, 1, 1),
    ("trunc", math.trunc, 1, 1),
    ("round", _round, 1, 2),
    ("int", int, 1, 1),
    ("float", float, 1, 1),
    # math
    ("sqrt", math.sqrt, 1, 1),
    ("exp", math.exp, 1, 1),
    ("log", _log, 1, 2),
    ("sin", math.sin, 1, 1),
    ("cos", math.cos, 1, 1),
    ("tan", math.tan, 1, 1),
    ("gcd", math.gcd, 2, 2),
    ("hypot", math.hypot, 2, 2),
]

global_env = {
    name: PrimitiveProcedure(name, fn, lo, hi)
    for name, fn, lo, hi in _BUILTINS
}
