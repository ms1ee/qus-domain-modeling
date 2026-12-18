"""Expression tree, values, evaluation rules and built-in functions."""


class Value:
    """Base class of all runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return self

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


def _type_name(v):
    if isinstance(v, Number):
        return "number"
    if isinstance(v, PrimitiveFunction):
        return "primitive function"
    if isinstance(v, LambdaFunction):
        return "lambda function"
    return type(v).__name__


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity is the number of required arguments, or None for variadic
    functions that accept one or more arguments.
    """

    def __init__(self, name, fn, arity):
        self.name = name
        self.fn = fn
        self.arity = arity

    def apply(self, args):
        if self.arity is None:
            if len(args) == 0:
                raise TypeError(
                    f"Invalid arguments: {self.name} expects at least 1 argument, got 0")
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} argument(s), "
                f"got {len(args)}")
        for a in args:
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric arguments, "
                    f"got {_type_name(a)}")
        result = self.fn(*[a.value for a in args])
        if isinstance(result, complex):
            raise ValueError("math domain error: result is not a real number")
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function with its captured environment (closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}")
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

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
        f = self.operator.eval(env)
        if f is None:
            return None
        args = []
        for operand in self.operands:
            v = operand.eval(env)
            if v is None:
                return None
            args.append(v)
        if isinstance(f, (PrimitiveFunction, LambdaFunction)):
            return f.apply(args)
        raise TypeError(f"Invalid arguments: {f} is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluates to a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


global_env = {}


def _register(name, fn, arity):
    global_env[name] = PrimitiveFunction(name, fn, arity)


_register("add", lambda a, b: a + b, 2)
_register("sub", lambda a, b: a - b, 2)
_register("mul", lambda a, b: a * b, 2)
_register("truediv", lambda a, b: a / b, 2)
_register("floordiv", lambda a, b: a // b, 2)
_register("mod", lambda a, b: a % b, 2)
_register("pow", lambda a, b: a ** b, 2)
_register("abs", lambda a: abs(a), 1)
_register("max", lambda *xs: max(xs), None)
_register("min", lambda *xs: min(xs), None)
_register("int", lambda a: int(a), 1)
_register("float", lambda a: float(a), 1)
