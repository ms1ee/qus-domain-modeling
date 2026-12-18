"""Expression tree, runtime values and built-in environment for PyCombinator."""

import operator


def type_name(value):
    """Return a human readable (Chinese) type name for a runtime value."""
    if isinstance(value, Number):
        return "数值"
    if isinstance(value, LambdaFunction):
        return "Lambda函数"
    if isinstance(value, PrimitiveFunction):
        return "原始函数"
    return type(value).__name__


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


class PrimitiveFunction(Value):
    """A built-in function. arity is None for variadic functions (at least one argument)."""

    def __init__(self, name, arity, fn):
        self.name = name
        self.arity = arity
        self.fn = fn

    def apply(self, args):
        """Apply the built-in function to a list of Values."""
        if self.arity is None:
            if len(args) == 0:
                raise TypeError(f"Invalid arguments: {self.name} requires at least one argument")
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} argument(s), got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} only accepts numbers, got {type_name(arg)}"
                )
        result = self.fn(*[arg.value for arg in args])
        if isinstance(result, complex):
            raise ValueError(f"{self.name} produced a complex result")
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        """Apply the lambda to a list of Values, returning a new Value (or None if undefined)."""
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} argument(s), got {len(args)}"
            )
        new_env = dict(self.env)
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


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
    """A name reference. Evaluates to None if the name is not bound in env."""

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
        if isinstance(func, (PrimitiveFunction, LambdaFunction)):
            return func.apply(args)
        raise TypeError(f"Invalid arguments: {type_name(func)} value is not callable")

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


def _to_int(x):
    return int(x)


def _to_float(x):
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
    "int": PrimitiveFunction("int", 1, _to_int),
    "float": PrimitiveFunction("float", 1, _to_float),
}
