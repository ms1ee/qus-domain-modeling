"""Expression tree, values, and evaluation for PyCombinator."""
import operator as _op


class Number:
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaFunction:
    """A user-defined anonymous function.

    The function captures the environment in which it was defined (closure).
    When called, the body is evaluated in the caller's environment (dynamic
    scoping), overlaid with the captured bindings and then the parameter
    bindings, so captured variables remain visible after the defining
    lambda has returned.
    """

    def __init__(self, parameters, body, closure=None):
        self.parameters = list(parameters)
        self.body = body
        self.closure = dict(closure) if closure is not None else {}

    def apply(self, args, env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        new_env = dict(env)
        new_env.update(self.closure)
        new_env.update(zip(self.parameters, args))
        return eval_expr(self.body, new_env)

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction:
    """A built-in function operating on numeric values."""

    def __init__(self, name, fn, arity):
        self.name = name
        self.fn = fn
        self.arity = arity  # None means one or more arguments

    def apply(self, args, env=None):
        if self.arity is None:
            if not args:
                raise TypeError(f"Invalid arguments: {self.name} requires at least one argument")
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} argument(s), "
                f"got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(f"Invalid arguments: {self.name} expects numeric arguments")
        return Number(self.fn(*[arg.value for arg in args]))

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, arity={self.arity!r})"


class Expr:
    """Base class of all expression nodes."""

    def eval(self, env):
        raise NotImplementedError


class Literal(Expr):
    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = eval_expr(self.operator, env)
        args = [eval_expr(operand, env) for operand in self.operands]
        if isinstance(fn, (PrimitiveFunction, LambdaFunction)):
            return fn.apply(args, env)
        raise TypeError(f"Invalid arguments: {fn} is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, closure=env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def eval_expr(expr, env):
    """Evaluate an expression, raising NameError for undefined names."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"未定义的名称: {expr.string}")
        raise NameError("未定义的名称")
    return value


global_env = {
    'add': PrimitiveFunction('add', _op.add, 2),
    'sub': PrimitiveFunction('sub', _op.sub, 2),
    'mul': PrimitiveFunction('mul', _op.mul, 2),
    'truediv': PrimitiveFunction('truediv', _op.truediv, 2),
    'floordiv': PrimitiveFunction('floordiv', _op.floordiv, 2),
    'mod': PrimitiveFunction('mod', _op.mod, 2),
    'pow': PrimitiveFunction('pow', _op.pow, 2),
    'abs': PrimitiveFunction('abs', abs, 1),
    'max': PrimitiveFunction('max', max, None),
    'min': PrimitiveFunction('min', min, None),
    'int': PrimitiveFunction('int', int, 1),
    'float': PrimitiveFunction('float', float, 1),
}
