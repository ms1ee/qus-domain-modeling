"""Expression tree classes, value classes and evaluation logic."""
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


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        new_env = dict(self.env)
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity is the required number of arguments, or None for a variadic
    function that requires at least one argument.
    """

    def __init__(self, name, arity, fn):
        self.name = name
        self.arity = arity
        self.fn = fn

    def apply(self, args):
        if self.arity is None:
            if len(args) < 1:
                raise TypeError(f"Invalid arguments: {self.name} requires at least 1 argument")
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} argument(s), "
                f"got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric arguments, "
                    f"got {type(arg).__name__}"
                )
        try:
            result = self.fn(*[arg.value for arg in args])
        except TypeError as e:
            raise TypeError(f"Invalid arguments: {e}") from e
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


def apply_procedure(func, args):
    """Apply a function value to a list of argument values."""
    if isinstance(func, (LambdaFunction, PrimitiveFunction)):
        return func.apply(args)
    raise TypeError(f"Invalid arguments: {func!r} is not a function")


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
        func = self.operator.eval(env)
        if func is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        return apply_procedure(func, args)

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


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


global_env = {
    "add": PrimitiveFunction("add", 2, operator.add),
    "sub": PrimitiveFunction("sub", 2, operator.sub),
    "mul": PrimitiveFunction("mul", 2, operator.mul),
    "truediv": PrimitiveFunction("truediv", 2, operator.truediv),
    "floordiv": PrimitiveFunction("floordiv", 2, operator.floordiv),
    "mod": PrimitiveFunction("mod", 2, operator.mod),
    "pow": PrimitiveFunction("pow", 2, operator.pow),
    "abs": PrimitiveFunction("abs", 1, abs),
    "max": PrimitiveFunction("max", None, _max),
    "min": PrimitiveFunction("min", None, _min),
    "int": PrimitiveFunction("int", 1, int),
    "float": PrimitiveFunction("float", 1, float),
}
