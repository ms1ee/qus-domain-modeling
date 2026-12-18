"""Expression AST nodes, runtime values, and built-in environment."""

import builtins
import operator


class Value:
    """Base class for runtime values."""

    def apply(self, args, caller_env):
        raise TypeError("Invalid arguments: value is not callable")


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaValue(Value):
    """A user-defined function (closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args, caller_env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        # Dynamic scoping: the body runs in the caller's environment.
        # Captured variables are used as a fallback for names the caller lacks.
        new_env = caller_env.copy()
        for name, value in self.env.items():
            if name not in new_env:
                new_env[name] = value
        for name, value in zip(self.parameters, args):
            new_env[name] = value
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaValue({self.parameters!r}, {self.body!r})"


class PrimitiveValue(Value):
    """A built-in function operating on numbers."""

    def __init__(self, name, func, min_args, max_args=None):
        self.name = name
        self.func = func
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args, caller_env):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"{self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments for '{self.name}': expected {expected} "
                f"argument(s), got {n}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for '{self.name}': expected numbers, "
                    f"got {type(arg).__name__}"
                )
        result = self.func(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveValue({self.name!r})"


class Expr:
    """Base class for AST nodes."""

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
    """A variable or function name. Returns None if the name is not bound."""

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
        return func.apply(args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a function value."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaValue(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _make_global_env():
    env = {}

    def add_prim(name, func, min_args, max_args=None):
        env[name] = PrimitiveValue(name, func, min_args, max_args)

    add_prim("add", operator.add, 2, 2)
    add_prim("sub", operator.sub, 2, 2)
    add_prim("mul", operator.mul, 2, 2)
    add_prim("truediv", operator.truediv, 2, 2)
    add_prim("floordiv", operator.floordiv, 2, 2)
    add_prim("mod", operator.mod, 2, 2)
    add_prim("pow", operator.pow, 2, 2)
    add_prim("abs", builtins.abs, 1, 1)
    add_prim("max", builtins.max, 1, None)
    add_prim("min", builtins.min, 1, None)
    add_prim("int", builtins.int, 1, 1)
    add_prim("float", builtins.float, 1, 1)
    return env


global_env = _make_global_env()
