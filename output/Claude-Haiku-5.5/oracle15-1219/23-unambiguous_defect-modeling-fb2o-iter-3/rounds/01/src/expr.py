"""Expression tree, values, built-in functions and evaluation for PyCombinator."""

import math


class Value:
    """Base class for all runtime values."""

    type_name = "value"


class Number(Value):
    """A numeric value."""

    type_name = "number"

    def __init__(self, value):
        self.value = value

    def __str__(self):
        value = self.value
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return str(value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

    type_name = "lambda"

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        """Apply the function to a list of argument values."""
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s) but got {len(args)}"
            )
        local_env = self.env.copy()
        local_env.update(zip(self.parameters, args))
        result = self.body.eval(local_env)
        if result is None:
            raise NameError(_undefined_message(self.body))
        return result

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    type_name = "primitive"

    def __init__(self, name, fn, min_args, max_args):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        """Apply the primitive to a list of argument values."""
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"{self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {expected} "
                f"argument(s) but got {count}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects number arguments "
                    f"but got {arg.type_name}"
                )
        return Number(self.fn(*[arg.value for arg in args]))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class Expr:
    """Base class for expression tree nodes."""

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
    """A name reference. Evaluates to None if the name is not bound."""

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
            raise NameError(_undefined_message(self.operator))
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                raise NameError(_undefined_message(operand))
            args.append(value)
        return _apply(fn, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _undefined_message(expr):
    if isinstance(expr, Name):
        return f"Undefined name: {expr.string}"
    return "Undefined value"


def _apply(fn, args):
    if isinstance(fn, (LambdaFunction, PrimitiveFunction)):
        return fn.apply(args)
    raise TypeError(f"Invalid arguments: {fn.type_name} value is not callable")


def _subtract(*xs):
    if len(xs) == 1:
        return -xs[0]
    return xs[0] - xs[1]


def _multiply(*xs):
    result = 1
    for x in xs:
        result *= x
    return result


def _divide(x, y):
    return x / y


def _floor_divide(x, y):
    return x // y


def _modulo(x, y):
    return x % y


def _power(x, y):
    return x ** y


_BUILTIN_SPECS = [
    (("+", "add"), lambda *xs: sum(xs), 1, None),
    (("-", "sub"), _subtract, 1, 2),
    (("*", "mul"), _multiply, 1, None),
    (("/", "div", "truediv"), _divide, 2, 2),
    (("//", "floordiv"), _floor_divide, 2, 2),
    (("%", "mod"), _modulo, 2, 2),
    (("**", "pow"), _power, 2, 2),
    (("max",), lambda *xs: max(xs), 1, None),
    (("min",), lambda *xs: min(xs), 1, None),
    (("abs",), abs, 1, 1),
    (("round",), round, 1, 2),
    (("floor",), math.floor, 1, 1),
    (("ceil",), math.ceil, 1, 1),
    (("sqrt",), math.sqrt, 1, 1),
    (("int",), int, 1, 1),
    (("float",), float, 1, 1),
]

global_env = {}
for _names, _fn, _lo, _hi in _BUILTIN_SPECS:
    for _name in _names:
        global_env[_name] = PrimitiveFunction(_name, _fn, _lo, _hi)
