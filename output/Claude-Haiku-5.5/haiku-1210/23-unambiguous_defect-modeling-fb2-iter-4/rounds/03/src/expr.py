"""Expression tree, runtime values, and built-in functions for PyCombinator."""
import math
import operator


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

    def __eq__(self, other):
        return isinstance(other, Number) and self.value == other.value

    def __hash__(self):
        return hash(("Number", self.value))


class PrimitiveFunction(Value):
    """A function implemented in Python.

    arity is the required number of arguments, a tuple of allowed argument
    counts, or None for a variadic function that accepts one or more arguments.
    """

    def __init__(self, name, fn, arity):
        self.name = name
        self.fn = fn
        self.arity = arity

    def apply(self, args):
        if self.arity is None:
            if len(args) < 1:
                raise TypeError(
                    f"Invalid arguments: {self.name} expects at least 1 argument, got 0"
                )
        elif isinstance(self.arity, tuple):
            if len(args) not in self.arity:
                raise TypeError(
                    f"Invalid arguments: {self.name} expects {self.arity} argument(s), got {len(args)}"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} argument(s), got {len(args)}"
            )
        return self.fn(*args)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, arity={self.arity!r})"


class LambdaFunction(Value):
    """A user-defined function that closes over its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), got {len(args)}"
            )
        local_env = self.env.copy()
        local_env.update(zip(self.parameters, args))
        return self.body.eval(local_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class of all expression nodes."""

    def eval(self, env):
        raise NotImplementedError

    def __eq__(self, other):
        return type(self) is type(other) and self.__dict__ == other.__dict__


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
    """A function call expression (also used for infix and prefix operators)."""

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
        if not isinstance(fn, Value):
            raise TypeError(f"Invalid arguments: {fn!r} is not a function")
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """An anonymous function definition."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (LambdaFunction, PrimitiveFunction)):
        return "function"
    return type(value).__name__


def _numeric_args(name, args):
    values = []
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: {name} expects numbers, got {_type_name(arg)}"
            )
        values.append(arg.value)
    return values


def _binary(name, op):
    def primitive(a, b):
        x, y = _numeric_args(name, (a, b))
        return Number(op(x, y))
    return primitive


def _unary(name, op):
    def primitive(a):
        (x,) = _numeric_args(name, (a,))
        return Number(op(x))
    return primitive


def _variadic(name, op):
    def primitive(*args):
        values = _numeric_args(name, args)
        return Number(op(values))
    return primitive


def _fold(name, op, min_args=1):
    """Build a left-folding primitive accepting any number of arguments."""
    def primitive(*args):
        values = _numeric_args(name, args)
        if len(values) < min_args:
            raise TypeError(
                f"Invalid arguments: {name} expects at least {min_args} argument(s), got {len(values)}"
            )
        result = values[0]
        for value in values[1:]:
            result = op(result, value)
        return Number(result)
    return primitive


def _div(x, y):
    if y == 0:
        raise ZeroDivisionError("division by zero")
    return x / y


def _floordiv(x, y):
    if y == 0:
        raise ZeroDivisionError("division by zero")
    return x // y


def _pow(x, y):
    result = x ** y
    if isinstance(result, complex):
        raise ValueError("math domain error: result is not a real number")
    return result


def _sub_prim(*args):
    values = _numeric_args("sub", args)
    if len(values) == 1:
        return Number(-values[0])
    result = values[0]
    for value in values[1:]:
        result = result - value
    return Number(result)


def _pow_prim(*args):
    values = _numeric_args("pow", args)
    if len(values) == 2:
        return Number(_pow(values[0], values[1]))
    try:
        return Number(pow(values[0], values[1], values[2]))
    except TypeError as err:
        raise TypeError(f"Invalid arguments: {err}") from err


def _plus(*args):
    values = _numeric_args("+", args)
    if len(values) == 1:
        return Number(+values[0])
    return Number(values[0] + values[1])


def _minus(*args):
    values = _numeric_args("-", args)
    if len(values) == 1:
        return Number(-values[0])
    return Number(values[0] - values[1])


def _build_global_env():
    env = {}
    env["+"] = PrimitiveFunction("+", _plus, (1, 2))
    env["-"] = PrimitiveFunction("-", _minus, (1, 2))

    env["add"] = PrimitiveFunction("add", _fold("add", operator.add), None)
    env["mul"] = PrimitiveFunction("mul", _fold("mul", operator.mul), None)
    env["*"] = PrimitiveFunction("*", _fold("*", operator.mul), None)
    env["sub"] = PrimitiveFunction("sub", _sub_prim, None)
    env["div"] = PrimitiveFunction("div", _fold("div", _div, 2), None)
    env["/"] = PrimitiveFunction("/", _fold("/", _div, 2), None)
    env["pow"] = PrimitiveFunction("pow", _pow_prim, (2, 3))
    env["**"] = PrimitiveFunction("**", _binary("**", _pow), 2)

    binary_ops = {
        "mod": operator.mod,
        "%": operator.mod,
        "//": _floordiv,
    }
    for name, op in binary_ops.items():
        env[name] = PrimitiveFunction(name, _binary(name, op), 2)

    unary_ops = {
        "neg": operator.neg,
        "abs": abs,
        "floor": math.floor,
        "ceil": math.ceil,
        "sqrt": math.sqrt,
        "round": round,
        "int": int,
        "float": float,
    }
    for name, op in unary_ops.items():
        env[name] = PrimitiveFunction(name, _unary(name, op), 1)

    variadic_ops = {"max": max, "min": min}
    for name, op in variadic_ops.items():
        env[name] = PrimitiveFunction(name, _variadic(name, op), None)

    # Aliases following Python's operator module naming.
    aliases = {
        "truediv": "/",
        "divide": "div",
        "floordiv": "//",
        "modulo": "mod",
        "multiply": "mul",
        "subtract": "sub",
        "addition": "add",
        "power": "pow",
        "negate": "neg",
        "pos": "+",
        "maximum": "max",
        "minimum": "min",
    }
    for alias, target in aliases.items():
        env[alias] = PrimitiveFunction(alias, env[target].fn, env[target].arity)
    return env


global_env = _build_global_env()
