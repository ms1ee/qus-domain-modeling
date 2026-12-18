"""Expression trees, runtime values, evaluation and built-in functions."""


# ---------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------

class Value:
    """Base class of all runtime values."""

    def __repr__(self):
        return f"{self.__class__.__name__}()"


def _type_name(obj):
    if isinstance(obj, Number):
        return "number"
    if isinstance(obj, LambdaFunction):
        return "lambda function"
    if isinstance(obj, PrimitiveFunction):
        return "primitive function"
    if obj is None:
        return "undefined value"
    return type(obj).__name__


def _invalid(detail):
    """Build the TypeError used for every argument/callability problem."""
    return TypeError(f"Invalid arguments: 类型错误 - {detail}")


def _coerce(arg):
    """Wrap plain Python numbers into Number; leave other objects unchanged."""
    if isinstance(arg, bool):
        return arg
    if isinstance(arg, (int, float)):
        return Number(arg)
    return arg


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity >= 0 means exactly `arity` arguments are required;
    arity < 0 means one or more arguments are accepted (variadic).
    """

    def __init__(self, name, arity, function):
        self.name = name
        self.arity = arity
        self.function = function

    def call(self, args):
        args = [_coerce(a) for a in args]
        if self.arity >= 0:
            if len(args) != self.arity:
                raise _invalid(
                    f"{self.name} expects {self.arity} argument(s), got {len(args)}"
                )
        elif not args:
            raise _invalid(f"{self.name} expects at least one argument, got 0")
        for arg in args:
            if not isinstance(arg, Number):
                raise _invalid(
                    f"{self.name} expects numeric arguments, got {_type_name(arg)}"
                )
        return Number(self.function([arg.value for arg in args]))

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


def apply_function(func, args):
    """Apply a function value to a list of argument values."""
    args = [_coerce(a) for a in args]
    if isinstance(func, LambdaFunction):
        if len(args) != len(func.parameters):
            raise _invalid(
                f"lambda expects {len(func.parameters)} argument(s), got {len(args)}"
            )
        env = func.env.copy()
        env.update(zip(func.parameters, args))
        return func.body.eval(env)
    if isinstance(func, PrimitiveFunction):
        return func.call(args)
    raise _invalid(f"{_type_name(func)} is not callable")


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
        func = self.operator.eval(env)
        if func is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        return apply_function(func, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluates to a closure over the current env."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in environment
# ---------------------------------------------------------------------------

global_env = {
    "add": PrimitiveFunction("add", 2, lambda xs: xs[0] + xs[1]),
    "sub": PrimitiveFunction("sub", 2, lambda xs: xs[0] - xs[1]),
    "mul": PrimitiveFunction("mul", 2, lambda xs: xs[0] * xs[1]),
    "truediv": PrimitiveFunction("truediv", 2, lambda xs: xs[0] / xs[1]),
    "floordiv": PrimitiveFunction("floordiv", 2, lambda xs: xs[0] // xs[1]),
    "mod": PrimitiveFunction("mod", 2, lambda xs: xs[0] % xs[1]),
    "pow": PrimitiveFunction("pow", 2, lambda xs: xs[0] ** xs[1]),
    "abs": PrimitiveFunction("abs", 1, lambda xs: abs(xs[0])),
    "max": PrimitiveFunction("max", -1, lambda xs: max(xs)),
    "min": PrimitiveFunction("min", -1, lambda xs: min(xs)),
    "int": PrimitiveFunction("int", 1, lambda xs: int(xs[0])),
    "float": PrimitiveFunction("float", 1, lambda xs: float(xs[0])),
}
