"""Expression AST, runtime values, and the evaluator for PyCombinator.

Evaluation uses dynamic scoping: a function body is evaluated in the
environment of its caller. Captured definition-time bindings are used only
as a fallback for names the caller does not define, which keeps closures
working.
"""

import builtins
import operator


class Value:
    """Base class of all runtime values."""

    type_name = "value"

    def apply(self, args, env):
        raise TypeError(f"Invalid arguments: {self.type_name} is not callable")


class Number(Value):
    """A numeric value."""

    type_name = "number"

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    type_name = "primitive function"
    VARIADIC = -1

    def __init__(self, name, arity, func):
        self.name = name
        self.arity = arity
        self.func = func

    def apply(self, args, env):
        if self.arity == self.VARIADIC:
            if len(args) == 0:
                raise TypeError(
                    f"Invalid arguments: '{self.name}' requires at least one argument"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {self.arity} "
                f"argument(s) but got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numeric arguments "
                    f"but got {arg.type_name}"
                )
        result = self.func(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"


class LambdaFunction(Value):
    """A user-defined anonymous function together with its captured environment."""

    type_name = "lambda function"

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args, env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s) "
                f"but got {len(args)}"
            )
        frame = dict(self.env)
        frame.update(env)
        frame.update(zip(self.parameters, args))
        result = self.body.eval(frame)
        if result is None:
            raise NameError("Undefined name in lambda body")
        return result

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>"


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
    """A variable or function name. Evaluates to None if undefined."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


def _describe(expr):
    if isinstance(expr, Name):
        return expr.string
    return repr(expr)


class CallExpr(Expr):
    """A function call such as ``add(1, 2)`` or ``(lambda x: x)(3)``."""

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
        return fn.apply(args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """An anonymous function definition: ``lambda params: body``."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


global_env = {
    "add": PrimitiveFunction("add", 2, operator.add),
    "sub": PrimitiveFunction("sub", 2, operator.sub),
    "mul": PrimitiveFunction("mul", 2, operator.mul),
    "truediv": PrimitiveFunction("truediv", 2, operator.truediv),
    "floordiv": PrimitiveFunction("floordiv", 2, operator.floordiv),
    "mod": PrimitiveFunction("mod", 2, operator.mod),
    "pow": PrimitiveFunction("pow", 2, operator.pow),
    "abs": PrimitiveFunction("abs", 1, builtins.abs),
    "max": PrimitiveFunction("max", PrimitiveFunction.VARIADIC, builtins.max),
    "min": PrimitiveFunction("min", PrimitiveFunction.VARIADIC, builtins.min),
    "int": PrimitiveFunction("int", 1, builtins.int),
    "float": PrimitiveFunction("float", 1, builtins.float),
}
