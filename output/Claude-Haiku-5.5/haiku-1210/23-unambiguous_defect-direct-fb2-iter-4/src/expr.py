"""Expression AST nodes, runtime values, and the global environment."""


def _describe(value):
    """Return a human-readable description of a runtime value for messages."""
    if isinstance(value, Procedure):
        return f"function {value}"
    if isinstance(value, Number):
        return f"number {value}"
    return repr(value)


def _evaluate(expr, env):
    """Evaluate a sub-expression and make sure it produced a value."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression refers to an undefined name")
    return value


def _format_number(value):
    """Format a number for display: integral floats lose '.0', floats use 10 significant digits."""
    if isinstance(value, float):
        if value.is_integer() and abs(value) < 1e15:
            return str(int(value))
        return format(value, ".10g")
    return str(value)


# ---------------------------------------------------------------------------
# Runtime values
# ---------------------------------------------------------------------------

class Value:
    """Base class for all runtime values."""

    def __repr__(self):
        return f"{type(self).__name__}()"


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __eq__(self, other):
        return isinstance(other, Number) and self.value == other.value

    def __hash__(self):
        return hash(("Number", self.value))

    def __str__(self):
        return _format_number(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class Procedure(Value):
    """Base class for callable values."""

    def apply(self, args):
        raise NotImplementedError


class PrimitiveProcedure(Procedure):
    """A built-in function implemented in Python."""

    def __init__(self, name, function):
        self.name = name
        self.function = function

    def apply(self, args):
        numbers = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for '{self.name}': "
                    f"expected numbers, got {_describe(arg)}"
                )
            numbers.append(arg.value)
        try:
            result = self.function(*numbers)
        except TypeError as error:
            raise TypeError(f"Invalid arguments for '{self.name}': {error}") from error
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Procedure):
    """A user-defined function with a closure over its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        return _evaluate(self.body, frame)

    def __str__(self):
        return f"<lambda: {', '.join(self.parameters)}>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Expression nodes
# ---------------------------------------------------------------------------

class Expr:
    """Base class for abstract syntax tree nodes."""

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
    """A name reference. Evaluates to None if the name is not bound."""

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
        procedure = _evaluate(self.operator, env)
        arguments = [_evaluate(operand, env) for operand in self.operands]
        if not isinstance(procedure, Procedure):
            raise TypeError(
                f"Invalid arguments: {_describe(procedure)} is not a function"
            )
        return procedure.apply(arguments)

    def __eq__(self, other):
        return (isinstance(other, CallExpr)
                and self.operator == other.operator
                and self.operands == other.operands)

    def __hash__(self):
        return hash(("CallExpr", repr(self)))

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression. Evaluates to a closure over a copy of the environment."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaProcedure(list(self.parameters), self.body, env.copy())

    def __eq__(self, other):
        return (isinstance(other, LambdaExpr)
                and self.parameters == other.parameters
                and self.body == other.body)

    def __hash__(self):
        return hash(("LambdaExpr", repr(self)))

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in functions
# ---------------------------------------------------------------------------

def _add(*xs):
    total = 0
    for x in xs:
        total += x
    return total


def _sub(a, b=None):
    if b is None:
        return -a
    return a - b


def _mul(*xs):
    product = 1
    for x in xs:
        product *= x
    return product


def _div(a, b):
    # Exact quotients of integers stay integers; otherwise true division.
    if isinstance(a, int) and isinstance(b, int) and b != 0 and a % b == 0:
        return a // b
    return a / b


def _floordiv(a, b):
    return a // b


def _mod(a, b):
    return a % b


def _pow(a, b):
    return a ** b


def _neg(a):
    return -a


def _abs(a):
    return abs(a)


def _max(*xs):
    if not xs:
        raise TypeError("max expects at least one argument")
    return max(xs)


def _min(*xs):
    if not xs:
        raise TypeError("min expects at least one argument")
    return min(xs)


def _to_int(x):
    return int(x)


def _to_float(x):
    return float(x)


_BUILTINS = {
    # Operator-named built-ins used by infix syntax.
    "+": _add,
    "-": _sub,
    "*": _mul,
    "/": _div,
    "//": _floordiv,
    "%": _mod,
    "**": _pow,
    # Named built-ins.
    "add": _add,
    "sub": _sub,
    "mul": _mul,
    "div": _div,
    "floordiv": _floordiv,
    "mod": _mod,
    "pow": _pow,
    "neg": _neg,
    "abs": _abs,
    "max": _max,
    "min": _min,
    "int": _to_int,
    "float": _to_float,
}

global_env = {name: PrimitiveProcedure(name, function)
              for name, function in _BUILTINS.items()}
