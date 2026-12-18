"""Expression AST nodes, runtime values, and built-in functions."""

import math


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

    def __eq__(self, other):
        if isinstance(other, Number):
            return self.value == other.value
        if isinstance(other, (int, float)) and not isinstance(other, bool):
            return self.value == other
        return NotImplemented

    def __hash__(self):
        return hash(self.value)


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def apply(self, args):
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for '{self.name}': "
                    f"expected numbers, got '{arg}'"
                )
        try:
            result = self.fn(*[arg.value for arg in args])
        except TypeError as e:
            raise TypeError(f"Invalid arguments for '{self.name}': {e}") from e
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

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
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        return self.body.eval(frame)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class for expression AST nodes."""

    def eval(self, env):
        raise NotImplementedError


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __eq__(self, other):
        if isinstance(other, Literal):
            return self.value == other.value
        if isinstance(other, (int, float)) and not isinstance(other, bool):
            return self.value == other
        return NotImplemented

    def __hash__(self):
        return hash(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A name reference. Evaluates to None if the name is undefined."""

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
        if not isinstance(fn, (PrimitiveFunction, LambdaFunction)):
            raise TypeError(f"'{fn}' is not callable")
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression, evaluating to a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in functions
# ---------------------------------------------------------------------------

def _add(*xs):
    return sum(xs)


def _sub(a, *rest):
    if not rest:
        return -a
    result = a
    for r in rest:
        result -= r
    return result


def _mul(*xs):
    return math.prod(xs)


def _div(a, b):
    if isinstance(a, int) and isinstance(b, int) and b != 0 and a % b == 0:
        return a // b
    return a / b


def _floordiv(a, b):
    return a // b


def _mod(a, b):
    return a % b


def _pow(a, b):
    result = a ** b
    if isinstance(result, complex):
        raise ValueError("result is not a real number")
    return result


def _neg(a):
    return -a


def _abs(a):
    return abs(a)


def _max(first, *rest):
    return max(first, *rest)


def _min(first, *rest):
    return min(first, *rest)


def _floor(a):
    return math.floor(a)


def _ceil(a):
    return math.ceil(a)


def _round(a, ndigits=None):
    return round(a, ndigits)


def _sqrt(a):
    return math.sqrt(a)


def _int(a):
    return int(a)


def _float(a):
    return float(a)


global_env = {
    "add": PrimitiveFunction("add", _add),
    "sub": PrimitiveFunction("sub", _sub),
    "mul": PrimitiveFunction("mul", _mul),
    "div": PrimitiveFunction("div", _div),
    "floordiv": PrimitiveFunction("floordiv", _floordiv),
    "mod": PrimitiveFunction("mod", _mod),
    "pow": PrimitiveFunction("pow", _pow),
    "neg": PrimitiveFunction("neg", _neg),
    "abs": PrimitiveFunction("abs", _abs),
    "max": PrimitiveFunction("max", _max),
    "min": PrimitiveFunction("min", _min),
    "floor": PrimitiveFunction("floor", _floor),
    "ceil": PrimitiveFunction("ceil", _ceil),
    "round": PrimitiveFunction("round", _round),
    "sqrt": PrimitiveFunction("sqrt", _sqrt),
    "int": PrimitiveFunction("int", _int),
    "float": PrimitiveFunction("float", _float),
    "+": PrimitiveFunction("+", _add),
    "-": PrimitiveFunction("-", _sub),
    "*": PrimitiveFunction("*", _mul),
    "/": PrimitiveFunction("/", _div),
    "//": PrimitiveFunction("//", _floordiv),
    "%": PrimitiveFunction("%", _mod),
    "**": PrimitiveFunction("**", _pow),
    "pi": Number(math.pi),
    "e": Number(math.e),
}
