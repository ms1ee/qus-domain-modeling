"""Expression tree, values, and evaluator for PyCombinator."""

import operator


class Value:
    """Base class of runtime values."""

    kind = "value"


class Number(Value):
    """A numeric value."""

    kind = "number"

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaFunction(Value):
    """A user-defined function with a captured environment (closure)."""

    kind = "lambda"

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        new_env = self.env.copy()
        for name, value in zip(self.parameters, args):
            new_env[name] = value
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    kind = "primitive"

    def __init__(self, name, fn, arity=None):
        self.name = name
        self.fn = fn
        self.arity = arity

    def apply(self, args):
        if self.arity is None:
            if len(args) < 1:
                raise TypeError(
                    f"Invalid arguments: {self.name} expects at least 1 argument"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} "
                f"argument(s), got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} requires numeric arguments, "
                    f"got {type(arg).__name__}"
                )
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<built-in {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class Expr:
    """Base class of expression tree nodes."""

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


def _undefined(expr):
    if isinstance(expr, Name):
        return NameError(f"Undefined name: {expr.string}")
    return NameError("Undefined name")


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = self.operator.eval(env)
        if fn is None:
            raise _undefined(self.operator)
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                raise _undefined(operand)
            args.append(value)
        if not isinstance(fn, (LambdaFunction, PrimitiveFunction)):
            raise TypeError(f"Invalid arguments: {fn} is not a function")
        return fn.apply(args)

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


def _max(*values):
    return max(values)


def _min(*values):
    return min(values)


global_env = {
    "add": PrimitiveFunction("add", operator.add, 2),
    "sub": PrimitiveFunction("sub", operator.sub, 2),
    "mul": PrimitiveFunction("mul", operator.mul, 2),
    "truediv": PrimitiveFunction("truediv", operator.truediv, 2),
    "floordiv": PrimitiveFunction("floordiv", operator.floordiv, 2),
    "mod": PrimitiveFunction("mod", operator.mod, 2),
    "pow": PrimitiveFunction("pow", operator.pow, 2),
    "abs": PrimitiveFunction("abs", abs, 1),
    "max": PrimitiveFunction("max", _max, None),
    "min": PrimitiveFunction("min", _min, None),
    "int": PrimitiveFunction("int", int, 1),
    "float": PrimitiveFunction("float", float, 1),
}
