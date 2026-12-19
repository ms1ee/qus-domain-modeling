"""Expression classes, runtime values, and the evaluator for PyCombinator."""

import math
from functools import reduce


class Value:
    """Base class of all runtime values."""

    type_name = "value"


class Number(Value):
    """A numeric value."""

    type_name = "number"

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"

    def __eq__(self, other):
        if isinstance(other, Number):
            return self.value == other.value
        if isinstance(other, (int, float)) and not isinstance(other, bool):
            return self.value == other
        return NotImplemented

    def __hash__(self):
        return hash(self.value)


class Procedure(Value):
    """Base class of callable values."""

    def apply(self, args):
        raise NotImplementedError


class PrimitiveFunction(Procedure):
    """A built-in function implemented in Python."""

    type_name = "primitive"

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def _arity_text(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.min_args == self.max_args:
            return f"{self.min_args}"
        return f"{self.min_args} to {self.max_args}"

    def apply(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            raise TypeError(
                f"Invalid arguments for {self.name}: expected {self._arity_text()} "
                f"argument(s), got {n}"
            )
        for a in args:
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments for {self.name}: expected numbers, got {a.type_name}"
                )
        return Number(self.fn(*[a.value for a in args]))

    def __str__(self):
        return f"<built-in function {self.name}>"


class LambdaFunction(Procedure):
    """A user-defined function with a captured environment (closure)."""

    type_name = "lambda"

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments for lambda: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"


class Expr:
    """Base class of all expression nodes."""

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

    def __eq__(self, other):
        if isinstance(other, Literal):
            return self.value == other.value
        return NotImplemented

    def __hash__(self):
        return hash(("Literal", self.value))


class Name(Expr):
    """A variable or function name. Evaluates to None if undefined."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"

    def __eq__(self, other):
        if isinstance(other, Name):
            return self.string == other.string
        return NotImplemented

    def __hash__(self):
        return hash(("Name", self.string))


class CallExpr(Expr):
    """A function call expression. Evaluates to None if any sub-expression is undefined."""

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
        if not isinstance(fn, Procedure):
            raise TypeError(f"{fn.type_name} value is not callable")
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"

    def __eq__(self, other):
        if isinstance(other, CallExpr):
            return self.operator == other.operator and list(self.operands) == list(other.operands)
        return NotImplemented

    def __hash__(self):
        return hash(repr(self))


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"

    def __eq__(self, other):
        if isinstance(other, LambdaExpr):
            return list(self.parameters) == list(other.parameters) and self.body == other.body
        return NotImplemented

    def __hash__(self):
        return hash(repr(self))


def find_undefined_name(expr, env, bound=frozenset()):
    """Return the first name in expr that is neither bound nor defined in env, else None."""
    if isinstance(expr, Name):
        if expr.string in bound or expr.string in env:
            return None
        return expr.string
    if isinstance(expr, CallExpr):
        for sub in [expr.operator, *expr.operands]:
            missing = find_undefined_name(sub, env, bound)
            if missing is not None:
                return missing
        return None
    if isinstance(expr, LambdaExpr):
        return find_undefined_name(expr.body, env, bound | frozenset(expr.parameters))
    return None


def _subtract_or_negate(*xs):
    if len(xs) == 1:
        return -xs[0]
    return reduce(lambda a, b: a - b, xs)


def _div(a, b):
    """Exact integer division yields an int; otherwise true division."""
    if isinstance(a, int) and isinstance(b, int) and b != 0 and a % b == 0:
        return a // b
    return a / b


_add = lambda *xs: sum(xs)
_mul = lambda *xs: math.prod(xs)
_mod = lambda a, b: a % b
_max = lambda *xs: max(xs)
_min = lambda *xs: min(xs)
_floordiv = lambda a, b: a // b
_pow = lambda a, b: a ** b
_sub2 = lambda a, b: a - b

global_env = {
    # Symbolic operator names
    "+": PrimitiveFunction("+", _add, 0),
    "-": PrimitiveFunction("-", _subtract_or_negate, 1),
    "*": PrimitiveFunction("*", _mul, 0),
    "/": PrimitiveFunction("/", _div, 2, 2),
    "//": PrimitiveFunction("//", _floordiv, 2, 2),
    "%": PrimitiveFunction("%", _mod, 2, 2),
    "**": PrimitiveFunction("**", _pow, 2, 2),
    # Named functions
    "add": PrimitiveFunction("add", _add, 0),
    "sub": PrimitiveFunction("sub", _sub2, 2, 2),
    "subtract": PrimitiveFunction("subtract", _sub2, 2, 2),
    "mul": PrimitiveFunction("mul", _mul, 0),
    "multiply": PrimitiveFunction("multiply", _mul, 0),
    "div": PrimitiveFunction("div", _div, 2, 2),
    "divide": PrimitiveFunction("divide", _div, 2, 2),
    "floordiv": PrimitiveFunction("floordiv", _floordiv, 2, 2),
    "mod": PrimitiveFunction("mod", _mod, 2, 2),
    "pow": PrimitiveFunction("pow", _pow, 2, 2),
    "neg": PrimitiveFunction("neg", lambda a: -a, 1, 1),
    "abs": PrimitiveFunction("abs", lambda a: abs(a), 1, 1),
    "max": PrimitiveFunction("max", _max, 1),
    "min": PrimitiveFunction("min", _min, 1),
    "floor": PrimitiveFunction("floor", lambda a: math.floor(a), 1, 1),
    "ceil": PrimitiveFunction("ceil", lambda a: math.ceil(a), 1, 1),
    "round": PrimitiveFunction("round", lambda a: round(a), 1, 1),
    "sqrt": PrimitiveFunction("sqrt", lambda a: math.sqrt(a), 1, 1),
    "int": PrimitiveFunction("int", lambda a: int(a), 1, 1),
    "float": PrimitiveFunction("float", lambda a: float(a), 1, 1),
}
