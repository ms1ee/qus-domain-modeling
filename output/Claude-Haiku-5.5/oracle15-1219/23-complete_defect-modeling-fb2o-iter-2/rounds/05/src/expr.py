"""Abstract syntax tree nodes, runtime values and the evaluator core."""


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, PrimitiveFunction):
        return "built-in function"
    return type(value).__name__


def check_defined(expr, value):
    """Raise NameError if evaluation of expr produced no value (undefined name)."""
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression has no value")
    return value


# ---------------------------------------------------------------------------
# Runtime values
# ---------------------------------------------------------------------------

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


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, arity, fn):
        self.name = name
        self.arity = arity  # None means variadic (at least one argument)
        self.fn = fn

    def apply(self, args):
        if self.arity is not None and len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {self.arity} "
                f"argument(s) but got {len(args)}"
            )
        if not args:
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects at least 1 argument"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects number arguments "
                    f"but got {_type_name(arg)}"
                )
        return self.fn(args)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


class LambdaFunction(Value):
    """A user-defined function with a captured (closure) environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: function expects {len(self.parameters)} "
                f"argument(s) but got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return check_defined(self.body, self.body.eval(new_env))

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>" if self.parameters else "<lambda>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in functions
# ---------------------------------------------------------------------------

def _add(args):
    return Number(args[0].value + args[1].value)


def _sub(args):
    return Number(args[0].value - args[1].value)


def _mul(args):
    return Number(args[0].value * args[1].value)


def _truediv(args):
    if args[1].value == 0:
        raise ZeroDivisionError("division by zero")
    return Number(args[0].value / args[1].value)


def _floordiv(args):
    if args[1].value == 0:
        raise ZeroDivisionError("integer division by zero")
    return Number(args[0].value // args[1].value)


def _mod(args):
    if args[1].value == 0:
        raise ZeroDivisionError("modulo by zero")
    return Number(args[0].value % args[1].value)


def _pow(args):
    return Number(args[0].value ** args[1].value)


def _abs(args):
    return Number(abs(args[0].value))


def _max(args):
    return Number(max(a.value for a in args))


def _min(args):
    return Number(min(a.value for a in args))


def _int(args):
    return Number(int(args[0].value))


def _float(args):
    return Number(float(args[0].value))


global_env = {
    "add": PrimitiveFunction("add", 2, _add),
    "sub": PrimitiveFunction("sub", 2, _sub),
    "mul": PrimitiveFunction("mul", 2, _mul),
    "truediv": PrimitiveFunction("truediv", 2, _truediv),
    "floordiv": PrimitiveFunction("floordiv", 2, _floordiv),
    "mod": PrimitiveFunction("mod", 2, _mod),
    "pow": PrimitiveFunction("pow", 2, _pow),
    "abs": PrimitiveFunction("abs", 1, _abs),
    "max": PrimitiveFunction("max", None, _max),
    "min": PrimitiveFunction("min", None, _min),
    "int": PrimitiveFunction("int", 1, _int),
    "float": PrimitiveFunction("float", 1, _float),
}


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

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
    """A name reference. Evaluates to None if the name is not bound in env."""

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
        func = check_defined(self.operator, self.operator.eval(env))
        args = [check_defined(op, op.eval(env)) for op in self.operands]
        if not isinstance(func, (PrimitiveFunction, LambdaFunction)):
            raise TypeError(f"{_type_name(func)} is not callable")
        return func.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluating it creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"
