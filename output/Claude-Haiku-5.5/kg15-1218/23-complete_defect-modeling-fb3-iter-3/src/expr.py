"""Expression tree nodes, runtime values, and the built-in environment."""

import operator as ops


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
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, arity=None):
        self.name = name
        self.fn = fn
        self.arity = arity  # None means variadic (at least one argument)

    def apply(self, args):
        if self.arity is None:
            if not args:
                raise TypeError(
                    f"Invalid arguments: '{self.name}' requires at least one argument"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {self.arity} "
                f"argument(s) but got {len(args)}"
            )
        if not all(isinstance(a, Number) for a in args):
            raise TypeError(
                f"Invalid arguments: '{self.name}' only accepts numeric arguments"
            )
        return Number(self.fn(*[a.value for a in args]))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, arity={self.arity!r})"


class LambdaFunction(Value):
    """A user-defined function together with its closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} "
                f"argument(s) but got {len(args)}"
            )
        local = self.env.copy()
        local.update(zip(self.parameters, args))
        return self.body.eval(local)

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>"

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
        if not isinstance(func, (PrimitiveFunction, LambdaFunction)):
            raise TypeError(f"Invalid arguments: {func!r} is not a function")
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
    """A lambda expression; evaluates to a closure over the current env."""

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


def _int(x):
    return int(x)


def _float(x):
    return float(x)


global_env = {
    "add": PrimitiveFunction("add", ops.add, 2),
    "sub": PrimitiveFunction("sub", ops.sub, 2),
    "mul": PrimitiveFunction("mul", ops.mul, 2),
    "truediv": PrimitiveFunction("truediv", ops.truediv, 2),
    "floordiv": PrimitiveFunction("floordiv", ops.floordiv, 2),
    "mod": PrimitiveFunction("mod", ops.mod, 2),
    "pow": PrimitiveFunction("pow", ops.pow, 2),
    "abs": PrimitiveFunction("abs", abs, 1),
    "max": PrimitiveFunction("max", _max, None),
    "min": PrimitiveFunction("min", _min, None),
    "int": PrimitiveFunction("int", _int, 1),
    "float": PrimitiveFunction("float", _float, 1),
}
