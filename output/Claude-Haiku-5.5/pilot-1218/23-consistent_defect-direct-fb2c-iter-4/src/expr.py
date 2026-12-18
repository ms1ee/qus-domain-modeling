"""Expression tree nodes, runtime values, and built-in functions for PyCombinator.

Scoping rules:
  * Dynamic scoping: a function body is evaluated in an environment derived from
    the environment of its caller (the caller's bindings are visible).
  * Closures: a lambda remembers the user-level bindings that were visible where it
    was created (built-in functions are never captured). Captured bindings take
    precedence over the caller's bindings, and parameters take precedence over both.
"""


class Value:
    """Base class of every runtime value."""


class Number(Value):
    """A numeric value wrapping a Python int or float."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


def _type_name(value):
    return "number" if isinstance(value, Number) else "function"


def _check_arity(name, count, min_args, max_args):
    if count < min_args or (max_args is not None and count > max_args):
        if max_args is None:
            expected = f"at least {min_args}"
        elif min_args == max_args:
            expected = str(min_args)
        else:
            expected = f"{min_args} to {max_args}"
        raise TypeError(
            f"Invalid arguments for '{name}': expected {expected} argument(s), got {count}"
        )


class PrimitiveFunction(Value):
    """A built-in function operating on numbers.

    ``fn`` receives plain Python numbers and returns a plain Python number.
    """

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args, env=None):
        _check_arity(self.name, len(args), self.min_args, self.max_args)
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for '{self.name}': expected numbers, "
                    f"got {_type_name(arg)}"
                )
        return Number(self.fn(*[arg.value for arg in args]))

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function value created by evaluating a LambdaExpr."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env  # captured (closure) bindings

    def apply(self, args, env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments for {self}: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        new_env = dict(env)            # dynamic: the caller's environment
        new_env.update(self.env)       # closure: captured bindings
        new_env.update(zip(self.parameters, args))
        result = self.body.eval(new_env)
        if result is None:
            raise undefined_error(self.body)
        return result

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def undefined_error(expr):
    """Build the NameError describing an expression that evaluated to nothing."""
    if isinstance(expr, Name):
        return NameError(f"Undefined name: '{expr.string}'")
    return NameError("Undefined value")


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
    """A variable or function name. Evaluates to None if the name is not in env."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A call expression: operator applied to a list of operand expressions."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = operands

    def eval(self, env):
        func = self.operator.eval(env)
        if func is None:
            raise undefined_error(self.operator)
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                raise undefined_error(operand)
            args.append(value)
        if not isinstance(func, (PrimitiveFunction, LambdaFunction)):
            raise TypeError(f"'{func}' is not a function")
        return func.apply(args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: ``lambda p1, p2, ...: body``."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        captured = {
            name: value
            for name, value in env.items()
            if global_env.get(name) is not value
        }
        return LambdaFunction(list(self.parameters), self.body, captured)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _add(*xs):
    total = 0
    for x in xs:
        total += x
    return total


def _sub(first, *rest):
    if not rest:
        return -first
    result = first
    for x in rest:
        result -= x
    return result


def _mul(*xs):
    result = 1
    for x in xs:
        result *= x
    return result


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


def _int(a):
    return int(a)


def _float(a):
    return float(a)


global_env = {
    "add": PrimitiveFunction("add", _add, 0, None),
    "sub": PrimitiveFunction("sub", _sub, 1, None),
    "mul": PrimitiveFunction("mul", _mul, 0, None),
    "truediv": PrimitiveFunction("truediv", _truediv, 2, 2),
    "floordiv": PrimitiveFunction("floordiv", _floordiv, 2, 2),
    "mod": PrimitiveFunction("mod", _mod, 2, 2),
    "pow": PrimitiveFunction("pow", _pow, 2, 2),
    "abs": PrimitiveFunction("abs", _abs, 1, 1),
    "max": PrimitiveFunction("max", _max, 1, None),
    "min": PrimitiveFunction("min", _min, 1, None),
    "int": PrimitiveFunction("int", _int, 1, 1),
    "float": PrimitiveFunction("float", _float, 1, 1),
}
