"""Expression AST nodes, runtime values and built-in functions."""

import builtins
import operator


class Value:
    """Base class for runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaFunction(Value):
    """A user-defined function with a captured environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return self.__str__()


class PrimitiveFunction(Value):
    """A built-in function. arity == -1 means variadic (at least one argument)."""

    def __init__(self, name, arity, func):
        self.name = name
        self.arity = arity
        self.func = func

    def apply(self, args):
        """Apply the primitive to a list of Values and return a Value."""
        if self.arity >= 0:
            if len(args) != self.arity:
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects {self.arity} "
                    f"argument(s) but got {len(args)}"
                )
        elif len(args) < 1:
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects at least 1 argument"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' requires numeric "
                    f"arguments, got {_describe(arg)}"
                )
        result = self.func(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return self.__str__()


def _describe(value):
    if isinstance(value, Number):
        return f"number {value}"
    if isinstance(value, (LambdaFunction, PrimitiveFunction)):
        return "function"
    return repr(value)


def apply_procedure(fn, args, caller_env):
    """Call a function value with already-evaluated arguments.

    Lambda bodies run with dynamic scoping: the caller's environment is
    visible, with the captured closure environment as fallback and the
    parameters bound on top.
    """
    if isinstance(fn, PrimitiveFunction):
        return fn.apply(args)
    if isinstance(fn, LambdaFunction):
        if len(args) != len(fn.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(fn.parameters)} "
                f"argument(s) but got {len(args)}"
            )
        frame = dict(fn.env)
        frame.update(caller_env)
        frame.update(zip(fn.parameters, args))
        return fn.body.eval(frame)
    raise TypeError(f"Invalid arguments: {_describe(fn)} is not a function")


class Expr:
    """Base class for expression nodes."""

    def eval(self, env):
        raise NotImplementedError


def _eval_operand(expr, env):
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression refers to an undefined name")
    return value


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
        self.operands = list(operands)

    def eval(self, env):
        fn = _eval_operand(self.operator, env)
        args = [_eval_operand(operand, env) for operand in self.operands]
        return apply_procedure(fn, args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: fn [parameters]: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _make_builtin_table():
    specs = [
        ("add", 2, operator.add),
        ("sub", 2, operator.sub),
        ("mul", 2, operator.mul),
        ("truediv", 2, operator.truediv),
        ("floordiv", 2, operator.floordiv),
        ("mod", 2, operator.mod),
        ("pow", 2, builtins.pow),
        ("abs", 1, builtins.abs),
        ("max", -1, builtins.max),
        ("min", -1, builtins.min),
        ("int", 1, builtins.int),
        ("float", 1, builtins.float),
    ]
    return {name: PrimitiveFunction(name, arity, func) for name, arity, func in specs}


global_env = _make_builtin_table()
