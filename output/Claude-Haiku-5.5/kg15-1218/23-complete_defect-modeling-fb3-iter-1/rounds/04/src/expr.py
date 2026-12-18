"""Abstract syntax tree nodes, runtime values and built-in functions."""


class Value:
    """Base class of all runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaFunction(Value):
    """A user-defined function together with its captured environment (closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity is the required number of arguments, or None for a variadic
    function that requires at least one argument.
    """

    def __init__(self, name, func, arity):
        self.name = name
        self.func = func
        self.arity = arity

    def apply(self, args):
        if self.arity is None:
            if not args:
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects at least 1 argument, got 0"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {self.arity} argument(s), got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numeric arguments, "
                    f"got {type(arg).__name__}"
                )
        return Number(self.func(*[arg.value for arg in args]))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


def apply_value(fn, args):
    """Apply a runtime value to a list of argument values."""
    if isinstance(fn, (LambdaFunction, PrimitiveFunction)):
        return fn.apply(args)
    raise TypeError(f"Invalid arguments: {type(fn).__name__} is not callable")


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
    """A variable or function name."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call. Evaluation returns None if any sub-expression is undefined."""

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
        return apply_value(fn, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluates to a closure over the current environment."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _add(a, b):
    return a + b


def _sub(a, b):
    return a - b


def _mul(a, b):
    return a * b


def _truediv(a, b):
    return a / b


def _floordiv(a, b):
    return a // b


def _mod(a, b):
    return a % b


def _pow(a, b):
    return a ** b


def _abs(a):
    return abs(a)


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


def _to_int(a):
    return int(a)


def _to_float(a):
    return float(a)


global_env = {
    "add": PrimitiveFunction("add", _add, 2),
    "sub": PrimitiveFunction("sub", _sub, 2),
    "mul": PrimitiveFunction("mul", _mul, 2),
    "truediv": PrimitiveFunction("truediv", _truediv, 2),
    "floordiv": PrimitiveFunction("floordiv", _floordiv, 2),
    "mod": PrimitiveFunction("mod", _mod, 2),
    "pow": PrimitiveFunction("pow", _pow, 2),
    "abs": PrimitiveFunction("abs", _abs, 1),
    "max": PrimitiveFunction("max", _max, None),
    "min": PrimitiveFunction("min", _min, None),
    "int": PrimitiveFunction("int", _to_int, 1),
    "float": PrimitiveFunction("float", _to_float, 1),
}
