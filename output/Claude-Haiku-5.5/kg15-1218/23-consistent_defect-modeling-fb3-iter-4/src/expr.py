"""Expression tree nodes, runtime values, and built-in functions."""

import operator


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


class Procedure(Value):
    """Base class of callable values."""

    def apply(self, args, env):
        raise NotImplementedError


class PrimitiveProcedure(Procedure):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, arity=None):
        self.name = name
        self.fn = fn
        self.arity = arity  # None means variadic (at least one argument)

    def apply(self, args, env):
        if self.arity is not None and len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {self.arity} "
                f"argument(s) but got {len(args)}"
            )
        if self.arity is None and not args:
            raise TypeError(
                f"Invalid arguments: '{self.name}' requires at least one argument"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numeric arguments "
                    f"but got {_type_name(arg)}"
                )
        try:
            result = self.fn(*[arg.value for arg in args])
        except (TypeError, ValueError) as e:
            raise TypeError(f"Invalid arguments for '{self.name}': {e}") from e
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaFunction(Procedure):
    """A user-defined anonymous function together with its closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args, env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} "
                f"argument(s) but got {len(args)}"
            )
        # Dynamic scoping: start from the caller's environment, then let the
        # captured closure bindings override it (closures), then bind params.
        frame = dict(env)
        frame.update(self.env)
        frame.update(zip(self.parameters, args))
        return evaluate(self.body, frame)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, Procedure):
        return "function"
    return type(value).__name__


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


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
    """A variable or built-in name reference."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression: operator(operand, ...)."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = evaluate(self.operator, env)
        args = [evaluate(operand, env) for operand in self.operands]
        if not isinstance(fn, Procedure):
            raise TypeError(f"Invalid arguments: {fn} is not a function")
        return fn.apply(args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda p1, p2: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def evaluate(expr, env):
    """Evaluate an expression, raising NameError for undefined names."""
    value = expr.eval(env)
    if value is None:
        name = getattr(expr, "string", None)
        raise NameError(f"name '{name}' is not defined")
    return value


global_env = {}
for _name, _fn, _arity in [
    ("add", operator.add, 2),
    ("sub", operator.sub, 2),
    ("mul", operator.mul, 2),
    ("truediv", operator.truediv, 2),
    ("floordiv", operator.floordiv, 2),
    ("mod", operator.mod, 2),
    ("pow", operator.pow, 2),
    ("abs", abs, 1),
    ("max", _max, None),
    ("min", _min, None),
    ("int", int, 1),
    ("float", float, 1),
]:
    global_env[_name] = PrimitiveProcedure(_name, _fn, _arity)
del _name, _fn, _arity
