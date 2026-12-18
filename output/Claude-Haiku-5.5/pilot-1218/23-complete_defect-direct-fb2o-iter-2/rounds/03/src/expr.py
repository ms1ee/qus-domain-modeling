"""Expression tree (AST), runtime values, and built-in functions for PyCombinator."""
import functools
import operator


class Value:
    """Base class of all runtime values."""

    def apply(self, args):
        raise TypeError(f"Invalid arguments: {self} is not a function")


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


def _type_name(value):
    return "number" if isinstance(value, Number) else "function"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args=1, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def _arity_text(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.min_args == self.max_args:
            return f"exactly {self.min_args}"
        return f"{self.min_args} to {self.max_args}"

    def apply(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            raise TypeError(
                f"Invalid arguments: '{self.name}' takes {self._arity_text()} "
                f"argument(s), but {n} given"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numbers, "
                    f"but got a {_type_name(arg)}"
                )
        return Number(self.fn(*[arg.value for arg in args]))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function closed over the environment where it was created."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"but {len(args)} given"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        if self.parameters:
            return f"<lambda {', '.join(self.parameters)}>"
        return "<lambda>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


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
    """A variable reference. Evaluates to None if the name is undefined."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression. Evaluates to None if any part is undefined."""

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
        return func.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression producing a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


global_env = {
    "add": PrimitiveFunction("add", lambda *xs: functools.reduce(operator.add, xs), 1, None),
    "sub": PrimitiveFunction("sub", operator.sub, 2, 2),
    "mul": PrimitiveFunction("mul", lambda *xs: functools.reduce(operator.mul, xs), 1, None),
    "truediv": PrimitiveFunction("truediv", operator.truediv, 2, 2),
    "floordiv": PrimitiveFunction("floordiv", operator.floordiv, 2, 2),
    "mod": PrimitiveFunction("mod", operator.mod, 2, 2),
    "pow": PrimitiveFunction("pow", operator.pow, 2, 2),
    "abs": PrimitiveFunction("abs", abs, 1, 1),
    "max": PrimitiveFunction("max", lambda *xs: max(xs), 1, None),
    "min": PrimitiveFunction("min", lambda *xs: min(xs), 1, None),
    "int": PrimitiveFunction("int", lambda x: int(x), 1, 1),
    "float": PrimitiveFunction("float", lambda x: float(x), 1, 1),
}
