"""Expression tree, runtime values, and evaluation for PyCombinator."""

import math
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


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    return type(value).__name__


class LambdaFunction(Value):
    """A user-defined function with a closure over its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def call(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        return self.body.eval(frame)

    def __str__(self):
        return "<lambda " + ", ".join(self.parameters) + ">"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity is the required number of arguments, or None for a variadic
    function that requires at least one argument.
    """

    def __init__(self, name, fn, arity):
        self.name = name
        self.fn = fn
        self.arity = arity

    def call(self, args):
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for '{self.name}': expected number, "
                    f"got {_type_name(arg)}"
                )
        if self.arity is None:
            if len(args) < 1:
                raise TypeError(
                    f"Invalid arguments for '{self.name}': at least one argument required"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments for '{self.name}': expected {self.arity} "
                f"argument(s), got {len(args)}"
            )
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<built-in {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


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
    """A variable or built-in function name. Evaluates to None if undefined."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call. Evaluates to None if any sub-expression is undefined."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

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
        if isinstance(fn, (LambdaFunction, PrimitiveFunction)):
            return fn.call(args)
        raise TypeError(f"Invalid operator: {_type_name(fn)} is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """An anonymous function definition; evaluates to a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _product(*xs):
    result = 1
    for x in xs:
        result *= x
    return result


global_env = {
    "add": PrimitiveFunction("add", lambda *xs: sum(xs), None),
    "sub": PrimitiveFunction("sub", lambda a, b: a - b, 2),
    "mul": PrimitiveFunction("mul", _product, None),
    "div": PrimitiveFunction("div", lambda a, b: a / b, 2),
    "mod": PrimitiveFunction("mod", lambda a, b: a % b, 2),
    "pow": PrimitiveFunction("pow", lambda a, b: math.pow(a, b), 2),
    "neg": PrimitiveFunction("neg", lambda a: -a, 1),
    "abs": PrimitiveFunction("abs", lambda a: abs(a), 1),
    "max": PrimitiveFunction("max", lambda *xs: max(xs), None),
    "min": PrimitiveFunction("min", lambda *xs: min(xs), None),
    "round": PrimitiveFunction("round", lambda a: round(a), 1),
    "int": PrimitiveFunction("int", lambda a: int(a), 1),
    "float": PrimitiveFunction("float", lambda a: float(a), 1),
}
