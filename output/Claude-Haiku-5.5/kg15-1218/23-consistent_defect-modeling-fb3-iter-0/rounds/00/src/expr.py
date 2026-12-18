"""Expression tree classes, runtime values, and built-in functions."""


class Value:
    """Base class for all runtime values."""

    def __repr__(self):
        return f"{type(self).__name__}()"


class Number(Value):
    """A numeric runtime value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaFunction(Value):
    """A user-defined function created by a lambda expression.

    It carries the parameter names, the body expression, and the
    environment captured at creation time (closure).
    """

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def __str__(self):
        return "<lambda (" + ", ".join(self.parameters) + ")>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function operating on numbers.

    arity is an integer for fixed-arity functions, or None for variadic
    functions (which require at least one argument).
    """

    def __init__(self, name, arity, function):
        self.name = name
        self.arity = arity
        self.function = function

    def call(self, args):
        if self.arity is None:
            if not args:
                raise TypeError(
                    f"Invalid arguments: {self.name} expects at least 1 argument, got 0"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} argument(s), "
                f"got {len(args)}"
            )
        values = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects number arguments, "
                    f"got {type(arg).__name__}"
                )
            values.append(arg.value)
        return Number(self.function(*values))

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


def apply_value(fn, args, env):
    """Apply a function value to a list of argument values.

    Dynamic scoping: a lambda body is evaluated in the environment of its
    caller, extended with the closure's captured bindings and the parameter
    bindings.
    """
    if isinstance(fn, PrimitiveFunction):
        return fn.call(args)
    if isinstance(fn, LambdaFunction):
        if len(args) != len(fn.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(fn.parameters)} argument(s), "
                f"got {len(args)}"
            )
        new_env = dict(env)
        new_env.update(fn.env)
        new_env.update(zip(fn.parameters, args))
        return fn.body.eval(new_env)
    raise TypeError(f"Invalid arguments: {type(fn).__name__} is not callable")


class Expr:
    """Base class for all expression nodes."""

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
        fn = self.operator.eval(env)
        if fn is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        return apply_value(fn, args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, dict(env))

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _make_primitives():
    def binary(name, op):
        return PrimitiveFunction(name, 2, op)

    def unary(name, op):
        return PrimitiveFunction(name, 1, op)

    def variadic(name, op):
        return PrimitiveFunction(name, None, op)

    return {
        "add": binary("add", lambda a, b: a + b),
        "sub": binary("sub", lambda a, b: a - b),
        "mul": binary("mul", lambda a, b: a * b),
        "truediv": binary("truediv", lambda a, b: a / b),
        "floordiv": binary("floordiv", lambda a, b: a // b),
        "mod": binary("mod", lambda a, b: a % b),
        "pow": binary("pow", lambda a, b: a ** b),
        "abs": unary("abs", lambda a: abs(a)),
        "max": variadic("max", lambda *vals: max(vals)),
        "min": variadic("min", lambda *vals: min(vals)),
        "int": unary("int", lambda a: int(a)),
        "float": unary("float", lambda a: float(a)),
    }


global_env = _make_primitives()
