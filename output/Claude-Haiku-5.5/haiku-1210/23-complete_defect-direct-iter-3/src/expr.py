"""Values, expression nodes, built-in functions and the evaluator for PyCombinator."""
import functools
import operator


class Value:
    """Base class for all runtime values."""

    def type_name(self):
        return "value"


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"

    def type_name(self):
        return "number"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def _arity_text(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.min_args == self.max_args:
            return str(self.min_args)
        return f"{self.min_args} to {self.max_args}"

    def apply(self, args):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self._arity_text()} "
                f"argument(s), got {count}"
            )
        numbers = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects number arguments, "
                    f"got {arg.type_name()}"
                )
            numbers.append(arg.value)
        return Number(self.fn(numbers))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"

    def type_name(self):
        return "function"


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"

    def type_name(self):
        return "function"


def apply_function(fn, args):
    """Apply a function value to a list of argument values."""
    if isinstance(fn, PrimitiveFunction):
        return fn.apply(args)
    if isinstance(fn, LambdaFunction):
        if len(args) != len(fn.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(fn.parameters)} argument(s), "
                f"got {len(args)}"
            )
        new_env = fn.env.copy()
        new_env.update(zip(fn.parameters, args))
        return fn.body.eval(new_env)
    raise TypeError(f"Invalid arguments: {fn.type_name()} value is not callable")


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
        self.operands = operands

    def eval(self, env):
        fn = self.operator.eval(env)
        if fn is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        return apply_function(fn, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _sub(args):
    if len(args) == 1:
        return -args[0]
    return functools.reduce(operator.sub, args[1:], args[0])


def _truediv(args):
    return functools.reduce(operator.truediv, args[1:], args[0])


global_env = {
    "add": PrimitiveFunction("add", lambda a: sum(a), 0),
    "sub": PrimitiveFunction("sub", _sub, 1),
    "mul": PrimitiveFunction("mul", lambda a: functools.reduce(operator.mul, a, 1), 0),
    "truediv": PrimitiveFunction("truediv", _truediv, 2),
    "abs": PrimitiveFunction("abs", lambda a: abs(a[0]), 1, 1),
    "max": PrimitiveFunction("max", lambda a: max(a), 1),
    "min": PrimitiveFunction("min", lambda a: min(a), 1),
}
