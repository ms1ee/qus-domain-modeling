"""Expression tree, values, and evaluation for PyCombinator."""


class Value:
    """Base class of all runtime values."""

    type_name = "value"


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
    """A built-in function implemented in Python.

    arity is an int for fixed arity, or None for variadic (at least one argument).
    """

    type_name = "primitive"

    def __init__(self, name, func, arity):
        self.name = name
        self.func = func
        self.arity = arity

    def apply(self, args):
        if self.arity is None:
            if len(args) < 1:
                raise TypeError(
                    f"Invalid arguments: '{self.name}' requires at least 1 argument"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {self.arity} "
                f"argument(s), got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numeric arguments, "
                    f"got {type(arg).type_name}"
                )
        result = self.func(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

    type_name = "lambda"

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
        new_env = self.env.copy()
        for name, value in zip(self.parameters, args):
            new_env[name] = value
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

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
        fn = self.operator.eval(env)
        if fn is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if not isinstance(fn, (LambdaFunction, PrimitiveFunction)):
            raise TypeError(
                f"Invalid arguments: {type(fn).type_name} value is not callable"
            )
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


global_env = {
    "add": PrimitiveFunction("add", lambda a, b: a + b, 2),
    "sub": PrimitiveFunction("sub", lambda a, b: a - b, 2),
    "mul": PrimitiveFunction("mul", lambda a, b: a * b, 2),
    "truediv": PrimitiveFunction("truediv", lambda a, b: a / b, 2),
    "floordiv": PrimitiveFunction("floordiv", lambda a, b: a // b, 2),
    "mod": PrimitiveFunction("mod", lambda a, b: a % b, 2),
    "pow": PrimitiveFunction("pow", lambda a, b: a ** b, 2),
    "abs": PrimitiveFunction("abs", lambda a: abs(a), 1),
    "max": PrimitiveFunction("max", lambda *xs: max(xs), None),
    "min": PrimitiveFunction("min", lambda *xs: min(xs), None),
    "int": PrimitiveFunction("int", lambda a: int(a), 1),
    "float": PrimitiveFunction("float", lambda a: float(a), 1),
}
