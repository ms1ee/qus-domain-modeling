"""Expression AST nodes, runtime values, and built-in functions."""

import math

from typing import Callable, Dict, List, Optional


# ---------------------------------------------------------------------------
# Runtime values
# ---------------------------------------------------------------------------

class Value:
    """Base class for all runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value) -> None:
        self.value = value

    def __str__(self) -> str:
        return str(self.value)

    def __repr__(self) -> str:
        return f"Number({self.value!r})"


class PrimitiveProcedure(Value):
    """A built-in function implemented in Python.

    `function` takes a list of Value arguments and returns a Value.
    """

    def __init__(self, name: str, function: Callable[[List[Value]], Value]) -> None:
        self.name = name
        self.function = function

    def apply(self, args: List[Value]) -> Value:
        return self.function(args)

    def __str__(self) -> str:
        return f"<built-in function {self.name}>"

    def __repr__(self) -> str:
        return f"PrimitiveProcedure({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function with its captured (closure) environment."""

    def __init__(self, parameters: List[str], body: "Expr", env: Dict[str, Value]) -> None:
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args: List[Value]) -> Value:
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} "
                f"argument(s) but got {len(args)}"
            )
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        result = self.body.eval(frame)
        if result is None:
            raise NameError("Undefined name in lambda body")
        return result

    def __str__(self) -> str:
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self) -> str:
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Expression nodes
# ---------------------------------------------------------------------------

def _eval_checked(expr: "Expr", env: Dict[str, Value]) -> Value:
    """Evaluate a sub-expression, raising NameError if it refers to an undefined name."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"Undefined name: '{expr.string}'")
        raise NameError("Undefined name")
    return value


class Expr:
    """Base class for expression nodes."""

    def eval(self, env: Dict[str, Value]) -> Optional[Value]:
        raise NotImplementedError


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value) -> None:
        self.value = value

    def eval(self, env: Dict[str, Value]) -> Value:
        return Number(self.value)

    def __repr__(self) -> str:
        return f"Literal({self.value!r})"


class Name(Expr):
    """A variable or function name."""

    def __init__(self, string: str) -> None:
        self.string = string

    def eval(self, env: Dict[str, Value]) -> Optional[Value]:
        return env.get(self.string)

    def __repr__(self) -> str:
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator: Expr, operands: List[Expr]) -> None:
        self.operator = operator
        self.operands = operands

    def eval(self, env: Dict[str, Value]) -> Value:
        procedure = _eval_checked(self.operator, env)
        args = [_eval_checked(operand, env) for operand in self.operands]
        if isinstance(procedure, (LambdaFunction, PrimitiveProcedure)):
            return procedure.apply(args)
        raise TypeError(f"'{type(procedure).__name__}' object is not callable")

    def __repr__(self) -> str:
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure over the current environment."""

    def __init__(self, parameters: List[str], body: Expr) -> None:
        self.parameters = parameters
        self.body = body

    def eval(self, env: Dict[str, Value]) -> Value:
        return LambdaFunction(list(self.parameters), self.body, env)

    def __repr__(self) -> str:
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in primitive functions
# ---------------------------------------------------------------------------

def _values(name: str, args: List[Value], minimum: int, maximum: Optional[int] = None) -> list:
    """Check argument count and types, returning the underlying Python numbers."""
    count = len(args)
    if count < minimum or (maximum is not None and count > maximum):
        if maximum is None:
            expected = f"at least {minimum}"
        elif minimum == maximum:
            expected = f"exactly {minimum}"
        else:
            expected = f"{minimum} to {maximum}"
        raise TypeError(
            f"Invalid arguments for '{name}': expected {expected} argument(s), got {count}"
        )
    values = []
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments for '{name}': expected a number, "
                f"got {type(arg).__name__}"
            )
        values.append(arg.value)
    return values


def _ints(name: str, args: List[Value], minimum: int, maximum: Optional[int] = None) -> list:
    """Like _values, but additionally requires integer arguments."""
    values = _values(name, args, minimum, maximum)
    for value in values:
        if not isinstance(value, int):
            raise TypeError(f"Invalid arguments for '{name}': expected integers")
    return values


def _add(args: List[Value]) -> Value:
    total = 0
    for value in _values("add", args, 0):
        total += value
    return Number(total)


def _sub(args: List[Value]) -> Value:
    values = _values("sub", args, 1)
    if len(values) == 1:
        return Number(-values[0])
    result = values[0]
    for value in values[1:]:
        result -= value
    return Number(result)


def _mul(args: List[Value]) -> Value:
    product = 1
    for value in _values("mul", args, 0):
        product *= value
    return Number(product)


def _div(args: List[Value]) -> Value:
    values = _values("div", args, 1)
    if len(values) == 1:
        values = [1, values[0]]
    result = values[0]
    for value in values[1:]:
        if value == 0:
            raise ZeroDivisionError("division by zero")
        result = result / value
    return Number(result)


def _floordiv(args: List[Value]) -> Value:
    a, b = _values("floordiv", args, 2, 2)
    if b == 0:
        raise ZeroDivisionError("division by zero")
    return Number(a // b)


def _mod(args: List[Value]) -> Value:
    a, b = _values("mod", args, 2, 2)
    if b == 0:
        raise ZeroDivisionError("modulo by zero")
    return Number(a % b)


def _pow(args: List[Value]) -> Value:
    base, exponent = _values("pow", args, 2, 2)
    result = base ** exponent
    if isinstance(result, complex):
        raise ValueError("math domain error")
    return Number(result)


def _max(args: List[Value]) -> Value:
    return Number(max(_values("max", args, 1)))


def _min(args: List[Value]) -> Value:
    return Number(min(_values("min", args, 1)))


def _abs(args: List[Value]) -> Value:
    return Number(abs(_values("abs", args, 1, 1)[0]))


def _neg(args: List[Value]) -> Value:
    return Number(-_values("neg", args, 1, 1)[0])


def _square(args: List[Value]) -> Value:
    value = _values("square", args, 1, 1)[0]
    return Number(value * value)


def _floor(args: List[Value]) -> Value:
    return Number(math.floor(_values("floor", args, 1, 1)[0]))


def _ceil(args: List[Value]) -> Value:
    return Number(math.ceil(_values("ceil", args, 1, 1)[0]))


def _trunc(args: List[Value]) -> Value:
    return Number(math.trunc(_values("trunc", args, 1, 1)[0]))


def _round(args: List[Value]) -> Value:
    return Number(round(_values("round", args, 1, 1)[0]))


def _sqrt(args: List[Value]) -> Value:
    value = _values("sqrt", args, 1, 1)[0]
    if value < 0:
        raise ValueError("math domain error")
    return Number(math.sqrt(value))


def _exp(args: List[Value]) -> Value:
    return Number(math.exp(_values("exp", args, 1, 1)[0]))


def _log(args: List[Value]) -> Value:
    values = _values("log", args, 1, 2)
    if values[0] <= 0:
        raise ValueError("math domain error")
    if len(values) == 1:
        return Number(math.log(values[0]))
    return Number(math.log(values[0], values[1]))


def _log10(args: List[Value]) -> Value:
    value = _values("log10", args, 1, 1)[0]
    if value <= 0:
        raise ValueError("math domain error")
    return Number(math.log10(value))


def _sin(args: List[Value]) -> Value:
    return Number(math.sin(_values("sin", args, 1, 1)[0]))


def _cos(args: List[Value]) -> Value:
    return Number(math.cos(_values("cos", args, 1, 1)[0]))


def _tan(args: List[Value]) -> Value:
    return Number(math.tan(_values("tan", args, 1, 1)[0]))


def _gcd(args: List[Value]) -> Value:
    return Number(math.gcd(*_ints("gcd", args, 2, 2)))


def _lcm(args: List[Value]) -> Value:
    a, b = _ints("lcm", args, 2, 2)
    if a == 0 or b == 0:
        return Number(0)
    return Number(abs(a * b) // math.gcd(a, b))


def _int(args: List[Value]) -> Value:
    return Number(int(_values("int", args, 1, 1)[0]))


def _float(args: List[Value]) -> Value:
    return Number(float(_values("float", args, 1, 1)[0]))


_BUILTINS = {
    # Addition
    "add": _add,
    "plus": _add,
    "sum": _add,
    "+": _add,
    # Subtraction and negation
    "sub": _sub,
    "subtract": _sub,
    "minus": _sub,
    "-": _sub,
    "neg": _neg,
    "negate": _neg,
    # Multiplication
    "mul": _mul,
    "multiply": _mul,
    "times": _mul,
    "prod": _mul,
    "*": _mul,
    "square": _square,
    # Division
    "div": _div,
    "divide": _div,
    "truediv": _div,
    "/": _div,
    # Integer division
    "floordiv": _floordiv,
    "floor_div": _floordiv,
    "idiv": _floordiv,
    "//": _floordiv,
    # Modulo and power
    "mod": _mod,
    "modulo": _mod,
    "%": _mod,
    "pow": _pow,
    "power": _pow,
    "**": _pow,
    # Extremes and absolute value
    "max": _max,
    "min": _min,
    "abs": _abs,
    # Rounding and roots
    "floor": _floor,
    "ceil": _ceil,
    "trunc": _trunc,
    "round": _round,
    "sqrt": _sqrt,
    # Exponentials, logarithms and trigonometry
    "exp": _exp,
    "log": _log,
    "ln": _log,
    "log10": _log10,
    "sin": _sin,
    "cos": _cos,
    "tan": _tan,
    # Number theory
    "gcd": _gcd,
    "lcm": _lcm,
    # Conversion
    "int": _int,
    "float": _float,
}

_CONSTANTS = {
    "pi": Number(math.pi),
    "e": Number(math.e),
}

global_env: Dict[str, Value] = {
    name: PrimitiveProcedure(name, function) for name, function in _BUILTINS.items()
}
global_env.update(_CONSTANTS)
