"""Expression tree, runtime values, and built-in functions for PyCombinator."""

import math


# ---------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------

class Value:
    """Base class of all runtime values."""

    def __str__(self):
        return repr(self)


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
    """A built-in function implemented in Python.

    fn receives the list of already-evaluated argument Values and returns a Value.
    arity is the required number of arguments, or None for variadic functions.
    """

    def __init__(self, name, fn, arity=None):
        self.name = name
        self.fn = fn
        self.arity = arity

    def apply(self, args):
        if self.arity is not None and len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments for '{self.name}': expected {self.arity} "
                f"argument(s), got {len(args)}"
            )
        return self.fn(args)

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

    def __str__(self):
        params = ", ".join(self.parameters)
        if params:
            return f"<lambda {params}: {self.body}>"
        return f"<lambda: {self.body}>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    return type(value).__name__


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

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

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A reference to a name. Evaluates to None if the name is not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __str__(self):
        return self.string

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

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

        if isinstance(func, PrimitiveFunction):
            return func.apply(args)
        if isinstance(func, LambdaFunction):
            if len(args) != len(func.parameters):
                raise TypeError(
                    f"Invalid arguments: expected {len(func.parameters)} "
                    f"argument(s), got {len(args)}"
                )
            frame = func.env.copy()
            frame.update(zip(func.parameters, args))
            return func.body.eval(frame)
        raise TypeError(f"Invalid arguments: {_type_name(func)} is not callable")

    def __str__(self):
        args = ", ".join(str(o) for o in self.operands)
        return f"{self.operator}({args})"

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __str__(self):
        params = ", ".join(self.parameters)
        if params:
            return f"lambda {params}: {self.body}"
        return f"lambda: {self.body}"

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in primitive functions
# ---------------------------------------------------------------------------

def _numbers(name, args, min_args=0, max_args=None):
    """Validate arguments are numbers and return their raw Python values."""
    if len(args) < min_args or (max_args is not None and len(args) > max_args):
        raise TypeError(
            f"Invalid arguments for '{name}': wrong number of arguments ({len(args)})"
        )
    values = []
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments for '{name}': expected numbers, "
                f"got {_type_name(arg)}"
            )
        values.append(arg.value)
    return values


def _divide(a, b):
    """Divide two numbers; exact integer division yields an int result."""
    if b == 0:
        raise ZeroDivisionError("division by zero")
    if isinstance(a, int) and isinstance(b, int) and a % b == 0:
        return a // b
    return a / b


def _prim_add(args):
    total = 0
    for x in _numbers("+", args):
        total += x
    return Number(total)


def _prim_sub(args):
    values = _numbers("-", args, min_args=1)
    if len(values) == 1:
        return Number(-values[0])
    result = values[0]
    for x in values[1:]:
        result -= x
    return Number(result)


def _prim_mul(args):
    product = 1
    for x in _numbers("*", args):
        product *= x
    return Number(product)


def _prim_div(args):
    values = _numbers("/", args, min_args=1)
    if len(values) == 1:
        return Number(_divide(1, values[0]))
    result = values[0]
    for x in values[1:]:
        result = _divide(result, x)
    return Number(result)


def _prim_floordiv(args):
    a, b = _numbers("//", args, 2, 2)
    if b == 0:
        raise ZeroDivisionError("division by zero")
    return Number(a // b)


def _prim_mod(args):
    a, b = _numbers("%", args, 2, 2)
    if b == 0:
        raise ZeroDivisionError("division by zero")
    return Number(a % b)


def _prim_pow(args):
    a, b = _numbers("**", args, 2, 2)
    return Number(a ** b)


def _prim_max(args):
    return Number(max(_numbers("max", args, min_args=1)))


def _prim_min(args):
    return Number(min(_numbers("min", args, min_args=1)))


def _prim_abs(args):
    (a,) = _numbers("abs", args, 1, 1)
    return Number(abs(a))


def _prim_sqrt(args):
    (a,) = _numbers("sqrt", args, 1, 1)
    if a < 0:
        raise ValueError("math domain error: sqrt of negative number")
    return Number(math.sqrt(a))


def _prim_int(args):
    (a,) = _numbers("int", args, 1, 1)
    return Number(int(a))


def _prim_float(args):
    (a,) = _numbers("float", args, 1, 1)
    return Number(float(a))


def _prim_round(args):
    (a,) = _numbers("round", args, 1, 1)
    return Number(round(a))


def _prim_floor(args):
    (a,) = _numbers("floor", args, 1, 1)
    return Number(math.floor(a))


def _prim_ceil(args):
    (a,) = _numbers("ceil", args, 1, 1)
    return Number(math.ceil(a))


def _prim_neg(args):
    (a,) = _numbers("neg", args, 1, 1)
    return Number(-a)


_PRIMITIVES = [
    (("+", "add", "plus"), _prim_add, None),
    (("-", "sub", "subtract", "minus"), _prim_sub, None),
    (("*", "mul", "multiply", "times"), _prim_mul, None),
    (("/", "div", "divide"), _prim_div, None),
    (("//", "floordiv"), _prim_floordiv, 2),
    (("%", "mod", "modulo"), _prim_mod, 2),
    (("**", "pow", "power"), _prim_pow, 2),
    (("max",), _prim_max, None),
    (("min",), _prim_min, None),
    (("abs",), _prim_abs, 1),
    (("sqrt",), _prim_sqrt, 1),
    (("int",), _prim_int, 1),
    (("float",), _prim_float, 1),
    (("round",), _prim_round, 1),
    (("floor",), _prim_floor, 1),
    (("ceil",), _prim_ceil, 1),
    (("neg",), _prim_neg, 1),
]

global_env = {}
for _names, _fn, _arity in _PRIMITIVES:
    for _name in _names:
        global_env[_name] = PrimitiveFunction(_name, _fn, _arity)
