"""Expression tree, runtime values, and evaluation with dynamic scoping."""
import builtins
import operator


class Value:
    """Base class of all runtime values."""

    def apply(self, args, env):
        raise TypeError(f"'{self}' is not a function")


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaFunction(Value):
    """A user-defined function created by a lambda expression."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args, env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        # Dynamic scoping: the body runs in the caller's environment.
        # Captured bindings only fill in names the caller does not define.
        new_env = dict(env)
        for key, value in self.env.items():
            new_env.setdefault(key, value)
        for name, value in zip(self.parameters, args):
            new_env[name] = value
        return _eval_checked(self.body, new_env)

    def __str__(self):
        return f"<function({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, func, arity=None):
        self.name = name
        self.func = func
        self.arity = arity

    def apply(self, args, env):
        if self.arity is not None and len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} argument(s), "
                f"got {len(args)}"
            )
        if self.arity is None and len(args) == 0:
            raise TypeError(f"Invalid arguments: {self.name} expects at least one argument")
        py_args = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric arguments, "
                    f"got {type(arg).__name__}"
                )
            py_args.append(arg.value)
        return Number(self.func(*py_args))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class Expr:
    """Base class of all expression nodes."""

    def eval(self, env):
        raise NotImplementedError


def _eval_checked(expr, env):
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression has no value")
    return value


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A reference to a name in the environment."""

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
        func = _eval_checked(self.operator, env)
        args = [_eval_checked(operand, env) for operand in self.operands]
        return func.apply(args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a function value."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(list(self.parameters), self.body, dict(env))

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _max(*args):
    return max(args)


def _min(*args):
    return min(args)


def _make_global_env():
    table = [
        ("add", operator.add, 2),
        ("sub", operator.sub, 2),
        ("mul", operator.mul, 2),
        ("truediv", operator.truediv, 2),
        ("floordiv", operator.floordiv, 2),
        ("mod", operator.mod, 2),
        ("pow", builtins.pow, 2),
        ("abs", builtins.abs, 1),
        ("max", _max, None),
        ("min", _min, None),
        ("int", builtins.int, 1),
        ("float", builtins.float, 1),
    ]
    env = {}
    for name, func, arity in table:
        env[name] = PrimitiveFunction(name, func, arity)
    return env


global_env = _make_global_env()
