"""Abstract syntax tree nodes, runtime values and built-in functions."""

import operator


# ---------------------------------------------------------------------------
# Runtime values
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


class LambdaFunction(Value):
    """A user-defined function created by a lambda expression.

    The body is evaluated in the environment of the caller (dynamic scoping).
    Variables that are not visible in the caller's environment are looked up
    in the environment captured when the lambda was created (closure).
    """

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args, env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        frame = dict(env)
        for name, value in self.env.items():
            frame.setdefault(name, value)
        frame.update(zip(self.parameters, args))
        return self.body.eval(frame)

    def __str__(self):
        return "<lambda>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args, env=None):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"{self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: {self.name} expects {expected} argument(s), got {count}"
            )
        return self.fn(args)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    return type(value).__name__


def _numbers(name, args):
    values = []
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: {name} expects numbers but got {_type_name(arg)}"
            )
        values.append(arg.value)
    return values


def _undefined_message(expr):
    if isinstance(expr, Name):
        return f"name '{expr.string}' is not defined"
    return "expression has no value (undefined name inside it)"


# ---------------------------------------------------------------------------
# Expression nodes
# ---------------------------------------------------------------------------

class Expr:
    """Base class of abstract syntax tree nodes."""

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
    """A name (variable or built-in function)."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A call expression: operator(operand, ...)."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        operator_value = self.operator.eval(env)
        if operator_value is None:
            raise NameError(_undefined_message(self.operator))
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                raise NameError(_undefined_message(operand))
            args.append(value)
        if isinstance(operator_value, (LambdaFunction, PrimitiveFunction)):
            return operator_value.apply(args, env)
        raise TypeError(f"'{operator_value}' is not a function and cannot be called")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda parameters: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in functions
# ---------------------------------------------------------------------------

def _binary(name, op):
    def run(args):
        a, b = _numbers(name, args)
        return Number(op(a, b))
    return run


def _unary(name, op):
    def run(args):
        (a,) = _numbers(name, args)
        return Number(op(a))
    return run


def _variadic(name, op):
    def run(args):
        return Number(op(_numbers(name, args)))
    return run


_BUILTIN_SPECS = [
    ("add", _binary("add", operator.add), 2, 2),
    ("sub", _binary("sub", operator.sub), 2, 2),
    ("mul", _binary("mul", operator.mul), 2, 2),
    ("truediv", _binary("truediv", operator.truediv), 2, 2),
    ("floordiv", _binary("floordiv", operator.floordiv), 2, 2),
    ("mod", _binary("mod", operator.mod), 2, 2),
    ("pow", _binary("pow", operator.pow), 2, 2),
    ("abs", _unary("abs", abs), 1, 1),
    ("max", _variadic("max", max), 1, None),
    ("min", _variadic("min", min), 1, None),
    ("int", _unary("int", int), 1, 1),
    ("float", _unary("float", float), 1, 1),
]

global_env = {}
for _name, _fn, _min, _max in _BUILTIN_SPECS:
    global_env[_name] = PrimitiveFunction(_name, _fn, _min, _max)
