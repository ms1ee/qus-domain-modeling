"""Expression tree, values, and evaluation for PyCombinator."""

import builtins
import operator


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


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, arity):
        self.name = name
        self.fn = fn
        # arity None means variadic (at least one argument).
        self.arity = arity

    def apply(self, args):
        if self.arity is None:
            if len(args) < 1:
                raise TypeError(
                    f"Invalid arguments: {self.name} requires at least 1 argument, "
                    f"got {len(args)}"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} requires {self.arity} argument(s), "
                f"got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numbers, "
                    f"got {type(arg).__name__}"
                )
        return Number(self.fn(*[arg.value for arg in args]))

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
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        frame = dict(self.env)
        frame.update(zip(self.parameters, args))
        return self.body.eval(frame)

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class of all expression nodes."""

    def eval(self, env):
        raise NotImplementedError


def _describe(expr):
    if isinstance(expr, Name):
        return expr.string
    return repr(expr)


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A name reference; eval returns None if the name is not bound."""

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
            raise NameError(f"Undefined name: {_describe(self.operator)}")
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                raise NameError(f"Undefined name: {_describe(operand)}")
            args.append(value)
        if not isinstance(fn, (PrimitiveFunction, LambdaFunction)):
            raise TypeError(f"Invalid arguments: {fn} is not callable")
        result = fn.apply(args)
        if result is None:
            raise NameError("Undefined name in function body")
        return result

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


def _max(*args):
    return builtins.max(args)


def _min(*args):
    return builtins.min(args)


global_env = {
    "add": PrimitiveFunction("add", operator.add, 2),
    "sub": PrimitiveFunction("sub", operator.sub, 2),
    "mul": PrimitiveFunction("mul", operator.mul, 2),
    "truediv": PrimitiveFunction("truediv", operator.truediv, 2),
    "floordiv": PrimitiveFunction("floordiv", operator.floordiv, 2),
    "mod": PrimitiveFunction("mod", operator.mod, 2),
    "pow": PrimitiveFunction("pow", operator.pow, 2),
    "abs": PrimitiveFunction("abs", builtins.abs, 1),
    "max": PrimitiveFunction("max", _max, None),
    "min": PrimitiveFunction("min", _min, None),
    "int": PrimitiveFunction("int", builtins.int, 1),
    "float": PrimitiveFunction("float", builtins.float, 1),
}
