"""Abstract syntax tree nodes, runtime values and built-in functions."""


class Value:
    """Base class of all runtime values."""

    def apply(self, args):
        raise TypeError(f"'{self}' is not a function")


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"

    def __eq__(self, other):
        if isinstance(other, Number):
            return self.value == other.value
        if isinstance(other, (int, float)) and not isinstance(other, bool):
            return self.value == other
        return NotImplemented

    def __hash__(self):
        return hash(self.value)


class PrimitiveProcedure(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"{self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {expected} argument(s) but got {n}"
            )
        return self.fn(args)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function closing over the environment where it was created."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} "
                f"argument(s) but got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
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
    """A variable or built-in function name. Evaluates to None if undefined."""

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
        self.operands = operands

    def eval(self, env):
        func = self.operator.eval(env)
        if func is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        return func.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def find_undefined_name(expr, env, bound=frozenset()):
    """Return the first name used in expr that is neither in env nor bound, or None."""
    if isinstance(expr, Name):
        if expr.string in bound or expr.string in env:
            return None
        return expr.string
    if isinstance(expr, CallExpr):
        found = find_undefined_name(expr.operator, env, bound)
        if found is not None:
            return found
        for operand in expr.operands:
            found = find_undefined_name(operand, env, bound)
            if found is not None:
                return found
        return None
    if isinstance(expr, LambdaExpr):
        return find_undefined_name(expr.body, env, bound | frozenset(expr.parameters))
    return None


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, PrimitiveProcedure):
        return "built-in function"
    return type(value).__name__


def _numbers(name, args):
    """Return the raw Python values of all args, checking they are all numbers."""
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments for '{name}': expected numbers but got {_type_name(arg)}"
            )
    return [arg.value for arg in args]


def _add(args):
    return Number(sum(_numbers("+", args)))


def _mul(args):
    result = 1
    for v in _numbers("*", args):
        result *= v
    return Number(result)


def _sub(args):
    vals = _numbers("-", args)
    if len(vals) == 1:
        return Number(-vals[0])
    return Number(vals[0] - vals[1])


def _div(args):
    a, b = _numbers("/", args)
    if b == 0:
        raise ZeroDivisionError("division by zero")
    return Number(a / b)


def _floordiv(args):
    a, b = _numbers("//", args)
    if b == 0:
        raise ZeroDivisionError("integer division by zero")
    return Number(a // b)


def _mod(args):
    a, b = _numbers("%", args)
    if b == 0:
        raise ZeroDivisionError("modulo by zero")
    return Number(a % b)


def _pow(args):
    a, b = _numbers("**", args)
    result = a ** b
    if isinstance(result, complex):
        raise TypeError("Invalid arguments for 'pow': result is not a real number")
    return Number(result)


def _max(args):
    return Number(max(_numbers("max", args)))


def _min(args):
    return Number(min(_numbers("min", args)))


def _abs(args):
    (a,) = _numbers("abs", args)
    return Number(abs(a))


def _int(args):
    (a,) = _numbers("int", args)
    return Number(int(a))


def _float(args):
    (a,) = _numbers("float", args)
    return Number(float(a))


_builtins = [
    (("+", "add"), _add, 0, None),
    (("*", "mul"), _mul, 0, None),
    (("-", "sub"), _sub, 1, 2),
    (("/", "div"), _div, 2, 2),
    (("//",), _floordiv, 2, 2),
    (("%", "mod"), _mod, 2, 2),
    (("**", "pow"), _pow, 2, 2),
    (("max",), _max, 1, None),
    (("min",), _min, 1, None),
    (("abs",), _abs, 1, 1),
    (("int",), _int, 1, 1),
    (("float",), _float, 1, 1),
]

global_env = {}
for _names, _fn, _lo, _hi in _builtins:
    for _name in _names:
        global_env[_name] = PrimitiveProcedure(_name, _fn, _lo, _hi)
