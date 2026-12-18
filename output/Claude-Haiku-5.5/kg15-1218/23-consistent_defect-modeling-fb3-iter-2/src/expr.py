"""Expression classes, runtime values, and the evaluator core."""

import operator


class Value:
    """Base class for all runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


def _describe(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, PrimitiveFunction):
        return f"primitive function '{value.name}'"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    return type(value).__name__


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity is the exact number of arguments, or None for a variadic
    function that requires at least one argument.
    """

    def __init__(self, name, arity, implementation):
        self.name = name
        self.arity = arity
        self.implementation = implementation

    def apply(self, args, env=None):
        if self.arity is None:
            if len(args) == 0:
                raise TypeError(
                    f"Invalid arguments: '{self.name}' requires at least one argument"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {self.arity} argument(s) "
                f"but got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' requires numeric arguments, "
                    f"got {_describe(arg)}"
                )
        result = self.implementation(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function with its defining (captured) environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args, env):
        """Apply the function. The body is evaluated in the caller's environment,
        extended with the captured environment and the parameter bindings."""
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s) "
                f"but got {len(args)}"
            )
        new_env = dict(env)
        new_env.update(self.env)
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r})"


class Expr:
    """Base class for expression nodes."""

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
    """A variable or function name."""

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
            return func.apply(args, env)
        if isinstance(func, LambdaFunction):
            return func.apply(args, env)
        raise TypeError(f"Invalid arguments: {_describe(func)} is not callable")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: fn [parameters]: body."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _int_convert(x):
    return int(x)


def _float_convert(x):
    return float(x)


global_env = {
    "add": PrimitiveFunction("add", 2, operator.add),
    "sub": PrimitiveFunction("sub", 2, operator.sub),
    "mul": PrimitiveFunction("mul", 2, operator.mul),
    "truediv": PrimitiveFunction("truediv", 2, operator.truediv),
    "floordiv": PrimitiveFunction("floordiv", 2, operator.floordiv),
    "mod": PrimitiveFunction("mod", 2, operator.mod),
    "pow": PrimitiveFunction("pow", 2, operator.pow),
    "abs": PrimitiveFunction("abs", 1, abs),
    "max": PrimitiveFunction("max", None, max),
    "min": PrimitiveFunction("min", None, min),
    "int": PrimitiveFunction("int", 1, _int_convert),
    "float": PrimitiveFunction("float", 1, _float_convert),
}
