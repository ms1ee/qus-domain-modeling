"""Expression tree, values, and evaluation for PyCombinator."""

import operator


class Value:
    """Base class for all runtime values."""

    kind = "value"

    def apply(self, args):
        raise TypeError("Invalid arguments: value is not a function")


class Number(Value):
    """A numeric value."""

    kind = "numeric"

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"

    def apply(self, args):
        raise TypeError(f"Invalid arguments: {self.value} is not a function")


class LambdaFunction(Value):
    """A user-defined function with a captured environment (closure)."""

    kind = "lambda"

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        new_env = self.env.copy()
        for name, arg in zip(self.parameters, args):
            new_env[name] = arg
        return self.body.eval(new_env)


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity < 0 means the function accepts one or more arguments.
    """

    kind = "primitive"

    def __init__(self, name, arity, fn):
        self.name = name
        self.arity = arity
        self.fn = fn

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"

    def apply(self, args):
        if self.arity >= 0:
            if len(args) != self.arity:
                raise TypeError(
                    f"Invalid arguments: {self.name} expects {self.arity} "
                    f"argument(s), got {len(args)}"
                )
        elif len(args) == 0:
            raise TypeError(
                f"Invalid arguments: {self.name} expects at least 1 argument"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric arguments"
                )
        result = self.fn(*[arg.value for arg in args])
        return Number(result)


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
    """A variable or built-in function name."""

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
        return func.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(list(self.parameters), self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _build_global_env():
    env = {
        "add": PrimitiveFunction("add", 2, operator.add),
        "sub": PrimitiveFunction("sub", 2, operator.sub),
        "mul": PrimitiveFunction("mul", 2, operator.mul),
        "truediv": PrimitiveFunction("truediv", 2, operator.truediv),
        "floordiv": PrimitiveFunction("floordiv", 2, operator.floordiv),
        "mod": PrimitiveFunction("mod", 2, operator.mod),
        "pow": PrimitiveFunction("pow", 2, operator.pow),
        "abs": PrimitiveFunction("abs", 1, abs),
        "max": PrimitiveFunction("max", -1, max),
        "min": PrimitiveFunction("min", -1, min),
        "int": PrimitiveFunction("int", 1, int),
        "float": PrimitiveFunction("float", 1, float),
    }
    return env


global_env = _build_global_env()
