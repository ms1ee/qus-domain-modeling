"""Abstract syntax tree nodes, runtime values and the global environment."""

import math


class Expr:
    """Base class for all expression nodes."""

    def eval(self, env):
        raise NotImplementedError


class Number:
    """A numeric runtime value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveProcedure:
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args=0, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def _arity_text(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.max_args == self.min_args:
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
                    f"Invalid arguments: '{self.name}' expects numbers, "
                    f"got {type_name(arg)}"
                )
        result = self.fn(*(arg.value for arg in args))
        if isinstance(result, complex):
            raise ValueError(f"math domain error in '{self.name}'")
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"


class LambdaProcedure:
    """A user-defined function closed over the environment it was created in."""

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
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        result = self.body.eval(new_env)
        if result is None:
            raise undefined_error(self.body)
        return result

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"


def type_name(value):
    """Return a human-readable type name for a runtime value."""
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (PrimitiveProcedure, LambdaProcedure)):
        return "function"
    return type(value).__name__


def undefined_error(expr):
    """Build the NameError used when an expression has no value."""
    if isinstance(expr, Name):
        return NameError(f"undefined name '{expr.string}'")
    return NameError("expression has no value (undefined name)")


def apply_procedure(fn, args):
    """Apply a runtime function value to a list of argument values."""
    if isinstance(fn, (PrimitiveProcedure, LambdaProcedure)):
        return fn.apply(args)
    raise TypeError(f"Invalid arguments: {type_name(fn)} is not a function")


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
            raise undefined_error(self.operator)
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                raise undefined_error(operand)
            args.append(value)
        return apply_procedure(fn, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _add(*xs):
    total = 0
    for x in xs:
        total += x
    return total


def _sub(a, b):
    return a - b


def _mul(*xs):
    product = 1
    for x in xs:
        product *= x
    return product


def _div(a, b):
    return a / b


def _floordiv(a, b):
    return a // b


def _mod(a, b):
    return a % b


def _pow(a, b):
    return a ** b


def _neg(a):
    return -a


def _abs(a):
    return abs(a)


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


def _int(a):
    return int(a)


def _float(a):
    return float(a)


def _round(a, ndigits=None):
    if ndigits is None:
        return round(a)
    return round(a, int(ndigits))


def _sqrt(a):
    return math.sqrt(a)


_BUILTINS = [
    ("add", _add, 0, None),
    ("sub", _sub, 2, 2),
    ("mul", _mul, 0, None),
    ("div", _div, 2, 2),
    ("floordiv", _floordiv, 2, 2),
    ("mod", _mod, 2, 2),
    ("pow", _pow, 2, 2),
    ("neg", _neg, 1, 1),
    ("abs", _abs, 1, 1),
    ("max", _max, 1, None),
    ("min", _min, 1, None),
    ("int", _int, 1, 1),
    ("float", _float, 1, 1),
    ("round", _round, 1, 2),
    ("sqrt", _sqrt, 1, 1),
]

global_env = {
    name: PrimitiveProcedure(name, fn, min_args, max_args)
    for name, fn, min_args, max_args in _BUILTINS
}

# Alternative spellings of the built-in functions.
_ALIASES = {
    "add": ["plus", "sum"],
    "sub": ["subtract", "minus"],
    "mul": ["multiply", "times", "product"],
    "div": ["divide", "truediv"],
    "floordiv": ["floor_div", "idiv", "floordivide"],
    "mod": ["modulo", "remainder"],
    "pow": ["power", "expt"],
    "neg": ["negate", "negative"],
    "abs": ["absolute", "absolute_value"],
    "max": ["maximum"],
    "min": ["minimum"],
    "int": ["to_int", "integer"],
    "float": ["to_float", "real"],
    "sqrt": ["square_root"],
}

for _target, _names in _ALIASES.items():
    for _name in _names:
        global_env[_name] = global_env[_target]
