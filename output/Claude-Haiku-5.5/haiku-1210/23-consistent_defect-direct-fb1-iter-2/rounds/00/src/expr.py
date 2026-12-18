"""Expression classes, runtime values and the built-in environment."""

import operator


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


def type_name(value):
    """Human readable type name of a runtime value."""
    if value is None:
        return "undefined"
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (PrimitiveFunction, LambdaFunction)):
        return "function"
    return type(value).__name__


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    fn receives the list of argument Values and returns a Value.
    """

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def call(self, args, env=None):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = str(self.min_args)
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {expected} "
                f"argument(s) but got {n}")
        return self.fn(args)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function together with its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def call(self, args, caller_env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} "
                f"argument(s) but got {len(args)}")
        # Dynamic scoping: the body runs in the caller's environment.
        # Captured (closure) bindings and then the parameters are layered on top.
        new_env = dict(caller_env)
        new_env.update(self.env)
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class of expression nodes."""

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
    """A variable or built-in function name."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A call expression: operator(operands...)."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        op = self.operator.eval(env)
        if op is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if isinstance(op, (PrimitiveFunction, LambdaFunction)):
            return op.call(args, env)
        raise TypeError(f"Invalid arguments: {op} is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """An anonymous function: fn [parameters]: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _numeric(name, args):
    values = []
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: '{name}' expects numbers but got {type_name(arg)}")
        values.append(arg.value)
    return values


def _binary(name, op):
    def fn(args):
        a, b = _numeric(name, args)
        return Number(op(a, b))
    return PrimitiveFunction(name, fn, 2, 2)


def _unary(name, op):
    def fn(args):
        (a,) = _numeric(name, args)
        return Number(op(a))
    return PrimitiveFunction(name, fn, 1, 1)


def _variadic(name, op):
    def fn(args):
        return Number(op(_numeric(name, args)))
    return PrimitiveFunction(name, fn, 1, None)


global_env = {
    "add": _binary("add", operator.add),
    "sub": _binary("sub", operator.sub),
    "mul": _binary("mul", operator.mul),
    "truediv": _binary("truediv", operator.truediv),
    "floordiv": _binary("floordiv", operator.floordiv),
    "mod": _binary("mod", operator.mod),
    "pow": _binary("pow", operator.pow),
    "abs": _unary("abs", abs),
    "max": _variadic("max", max),
    "min": _variadic("min", min),
    "int": _unary("int", int),
    "float": _unary("float", float),
}
