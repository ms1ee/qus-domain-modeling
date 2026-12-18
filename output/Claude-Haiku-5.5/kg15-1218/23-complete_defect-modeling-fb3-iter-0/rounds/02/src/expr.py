"""Expression tree, values, and evaluation for PyCombinator."""


class Value:
    """Base class for all runtime values."""
    kind = "value"


class Number(Value):
    """A numeric value."""
    kind = "number"

    def __init__(self, value):
        self.value = value

    def __eq__(self, other):
        if isinstance(other, Number):
            return self.value == other.value
        if isinstance(other, (int, float)) and not isinstance(other, bool):
            return self.value == other
        return NotImplemented

    def __hash__(self):
        return hash(self.value)

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity is the required number of arguments; a negative arity means
    the function accepts one or more arguments.
    """
    kind = "primitive"

    def __init__(self, name, arity, function):
        self.name = name
        self.arity = arity
        self.function = function

    def apply(self, args):
        if self.arity >= 0:
            if len(args) != self.arity:
                raise TypeError(
                    f"Invalid arguments: {self.name} expects {self.arity} "
                    f"argument(s) but got {len(args)}")
        elif len(args) < 1:
            raise TypeError(
                f"Invalid arguments: {self.name} expects at least 1 argument")
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} requires numeric arguments, "
                    f"got {_type_name(arg)}")
        return Number(self.function(*[arg.value for arg in args]))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity})"


class LambdaFunction(Value):
    """A user-defined function together with its captured environment."""
    kind = "lambda"

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: function expects {len(self.parameters)} "
                f"argument(s) but got {len(args)}")
        new_env = dict(self.env)
        new_env.update(zip(self.parameters, args))
        return _checked(self.body, new_env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    return type(value).__name__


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

    def __eq__(self, other):
        return isinstance(other, Literal) and self.value == other.value

    def __hash__(self):
        return hash(("Literal", self.value))

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A reference to a name. Evaluates to None if the name is not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __eq__(self, other):
        return isinstance(other, Name) and self.string == other.string

    def __hash__(self):
        return hash(("Name", self.string))

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = _checked(self.operator, env)
        args = [_checked(operand, env) for operand in self.operands]
        if isinstance(fn, (PrimitiveFunction, LambdaFunction)):
            return fn.apply(args)
        raise TypeError(
            f"Invalid arguments: {_type_name(fn)} is not callable")

    def __eq__(self, other):
        return (isinstance(other, CallExpr)
                and self.operator == other.operator
                and self.operands == other.operands)

    def __hash__(self):
        return hash(("CallExpr", self.operator, tuple(self.operands)))

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda parameters: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __eq__(self, other):
        return (isinstance(other, LambdaExpr)
                and self.parameters == other.parameters
                and self.body == other.body)

    def __hash__(self):
        return hash(("LambdaExpr", tuple(self.parameters), self.body))

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _checked(expr, env):
    """Evaluate expr and raise NameError if it yields no value."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression has no value")
    return value


def evaluate(expr, env):
    """Evaluate a top-level expression in env, raising on undefined names."""
    return _checked(expr, env)


def _sub(a, b):
    return a - b


def _truediv(a, b):
    return a / b


def _floordiv(a, b):
    return a // b


def _mod(a, b):
    return a % b


def _pow(a, b):
    return a ** b


def _int(a):
    return int(a)


def _float(a):
    return float(a)


global_env = {
    "add": PrimitiveFunction("add", 2, lambda a, b: a + b),
    "sub": PrimitiveFunction("sub", 2, _sub),
    "mul": PrimitiveFunction("mul", 2, lambda a, b: a * b),
    "truediv": PrimitiveFunction("truediv", 2, _truediv),
    "floordiv": PrimitiveFunction("floordiv", 2, _floordiv),
    "mod": PrimitiveFunction("mod", 2, _mod),
    "pow": PrimitiveFunction("pow", 2, _pow),
    "abs": PrimitiveFunction("abs", 1, lambda a: abs(a)),
    "max": PrimitiveFunction("max", -1, lambda *xs: max(xs)),
    "min": PrimitiveFunction("min", -1, lambda *xs: min(xs)),
    "int": PrimitiveFunction("int", 1, _int),
    "float": PrimitiveFunction("float", 1, _float),
}
