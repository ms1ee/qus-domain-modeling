"""Expression tree, values, evaluation, and built-in functions."""

import operator

# ---------------------------------------------------------------------------
# Error reporting (used to explain why an evaluation returned None)
# ---------------------------------------------------------------------------

_last_error = None


def report_error(message):
    """Record the first failure reason of the current evaluation."""
    global _last_error
    if _last_error is None:
        _last_error = message


def last_error():
    """Return the recorded failure reason, or None."""
    return _last_error


def clear_error():
    """Forget any recorded failure reason."""
    global _last_error
    _last_error = None


# ---------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------

class Number:
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaFunction:
    """A user-defined function with its definition environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args, caller_env):
        """Evaluate the body in the caller's environment (dynamic scoping),
        with the definition environment (closure) and parameters layered on top."""
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: function expects {len(self.parameters)} "
                f"argument(s), but got {len(args)}"
            )
        frame = dict(caller_env)
        frame.update(self.env)
        frame.update(zip(self.parameters, args))
        return self.body.eval(frame)

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>" if self.parameters else "<lambda>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction:
    """A built-in function operating on numbers."""

    def __init__(self, name, func, min_args, max_args):
        self.name = name
        self.func = func
        self.min_args = min_args
        self.max_args = max_args

    def _arity_text(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.min_args == self.max_args:
            return f"{self.min_args}"
        return f"{self.min_args} to {self.max_args}"

    def apply(self, args):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {self._arity_text()} "
                f"argument(s), but got {count}"
            )
        for index, arg in enumerate(args):
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numbers, but argument "
                    f"{index + 1} is a {_type_name(arg)}"
                )
        return Number(self.func(*(arg.value for arg in args)))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "function"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    return type(value).__name__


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
    """A variable or function name."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        if self.string in env:
            return env[self.string]
        report_error(f"Undefined name: '{self.string}'")
        return None

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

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
        if isinstance(func, PrimitiveFunction):
            return func.apply(args)
        if isinstance(func, LambdaFunction):
            return func.apply(args, env)
        raise TypeError(f"Invalid arguments: {func} is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """An anonymous function definition: fn [params]: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, dict(env))

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in environment
# ---------------------------------------------------------------------------

def _prim(name, func, min_args, max_args):
    return PrimitiveFunction(name, func, min_args, max_args)


global_env = {
    "add": _prim("add", operator.add, 2, 2),
    "sub": _prim("sub", operator.sub, 2, 2),
    "mul": _prim("mul", operator.mul, 2, 2),
    "truediv": _prim("truediv", operator.truediv, 2, 2),
    "floordiv": _prim("floordiv", operator.floordiv, 2, 2),
    "mod": _prim("mod", operator.mod, 2, 2),
    "pow": _prim("pow", operator.pow, 2, 2),
    "abs": _prim("abs", abs, 1, 1),
    "max": _prim("max", lambda *xs: max(xs), 1, None),
    "min": _prim("min", lambda *xs: min(xs), 1, None),
    "int": _prim("int", lambda x: int(x), 1, 1),
    "float": _prim("float", lambda x: float(x), 1, 1),
}
