"""Expression AST, runtime values, built-in functions and evaluator."""

import math
import functools
import operator


# ---------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------

class Value:
    """Base class of all runtime values."""

    def apply(self, args):
        raise TypeError(f"Invalid arguments: {self} is not a function")


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaFunction(Value):
    """A user-defined function with a captured (closure) environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def apply(self, args):
        for arg in args:
            if not isinstance(arg, Number):
                kind = "function" if isinstance(arg, Value) else type(arg).__name__
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric arguments, "
                    f"got {kind}"
                )
        try:
            result = self.fn(*[arg.value for arg in args])
        except TypeError as e:
            raise TypeError(f"Invalid arguments: {self.name} ({e})") from e
        return Number(result)

    def __str__(self):
        return f"<built-in {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


# ---------------------------------------------------------------------------
# Built-in functions
# ---------------------------------------------------------------------------

def _add(*xs):
    return sum(xs)


def _sub(a, b):
    return a - b


def _mul(*xs):
    return functools.reduce(operator.mul, xs, 1)


def _div(a, b):
    if isinstance(a, int) and isinstance(b, int) and b != 0 and a % b == 0:
        return a // b
    return a / b


def _floordiv(a, b):
    return a // b


def _mod(a, b):
    return a % b


def _pow(a, b):
    return a ** b


def _neg(a):
    return -a


def _max(*xs):
    if not xs:
        raise TypeError("max requires at least one argument")
    return max(xs)


def _min(*xs):
    if not xs:
        raise TypeError("min requires at least one argument")
    return min(xs)


_BUILTINS = [
    ("add", _add),
    ("sub", _sub),
    ("mul", _mul),
    ("div", _div),
    ("floordiv", _floordiv),
    ("mod", _mod),
    ("pow", _pow),
    ("neg", _neg),
    ("abs", abs),
    ("max", _max),
    ("min", _min),
    ("round", round),
    ("floor", math.floor),
    ("ceil", math.ceil),
    ("sqrt", math.sqrt),
    ("int", int),
    ("float", float),
]

_ALIASES = [
    ("+", "add"),
    ("plus", "add"),
    ("-", "sub"),
    ("minus", "sub"),
    ("subtract", "sub"),
    ("*", "mul"),
    ("times", "mul"),
    ("multiply", "mul"),
    ("/", "div"),
    ("divide", "div"),
    ("//", "floordiv"),
    ("quotient", "floordiv"),
    ("%", "mod"),
    ("modulo", "mod"),
    ("**", "pow"),
    ("power", "pow"),
    ("expt", "pow"),
    ("negate", "neg"),
    ("absolute", "abs"),
    ("maximum", "max"),
    ("minimum", "min"),
]

global_env = {}
for _name, _fn in _BUILTINS:
    global_env[_name] = PrimitiveFunction(_name, _fn)
for _alias, _target in _ALIASES:
    global_env[_alias] = global_env[_target]


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

class Expr:
    """Base class of all abstract syntax tree nodes."""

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
        fn = self.operator.eval(env)
        if fn is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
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


def find_undefined(expr, env, bound=frozenset()):
    """Return a list of names used in expr that are neither in env nor bound."""
    found = []
    _collect_undefined(expr, env, frozenset(bound), found)
    return found


def _collect_undefined(expr, env, bound, found):
    if isinstance(expr, Name):
        if (expr.string not in env and expr.string not in bound
                and expr.string not in found):
            found.append(expr.string)
    elif isinstance(expr, CallExpr):
        _collect_undefined(expr.operator, env, bound, found)
        for operand in expr.operands:
            _collect_undefined(operand, env, bound, found)
    elif isinstance(expr, LambdaExpr):
        _collect_undefined(expr.body, env, bound | set(expr.parameters), found)
    # Literal has no names.
