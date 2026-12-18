"""Expression AST, runtime values, primitive functions and evaluation."""

import functools
import math
import operator


class Value:
    """Base class for runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __eq__(self, other):
        return isinstance(other, Number) and self.value == other.value

    def __hash__(self):
        return hash(('Number', self.value))

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return 'Number(%r)' % (self.value,)


class LambdaFunction(Value):
    """A user-defined function with a captured environment (closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def __str__(self):
        return '<lambda(%s)>' % ', '.join(self.parameters)

    def __repr__(self):
        return 'LambdaFunction(%r, %r)' % (self.parameters, self.body)


def _type_name(value):
    if isinstance(value, Number):
        return 'number'
    if isinstance(value, LambdaFunction):
        return 'function'
    if isinstance(value, PrimitiveFunction):
        return 'primitive function'
    return type(value).__name__


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, func, min_args, max_args=None):
        self.name = name
        self.func = func
        self.min_args = min_args
        self.max_args = max_args

    def __str__(self):
        return '<primitive %s>' % self.name

    def __repr__(self):
        return 'PrimitiveFunction(%r)' % (self.name,)

    def apply(self, args):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            if self.max_args is None:
                expected = 'at least %d' % self.min_args
            elif self.min_args == self.max_args:
                expected = '%d' % self.min_args
            else:
                expected = '%d to %d' % (self.min_args, self.max_args)
            raise TypeError('Invalid arguments for %s: expected %s argument(s) but got %d'
                            % (self.name, expected, count))
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError('Invalid arguments for %s: expected numbers but got %s'
                                % (self.name, _type_name(arg)))
        try:
            result = self.func([arg.value for arg in args])
        except TypeError as e:
            raise TypeError('Invalid arguments for %s: %s' % (self.name, e)) from e
        if isinstance(result, complex):
            raise TypeError('Invalid arguments for %s: result is not a real number' % self.name)
        return Number(result)


def apply_value(fn, args):
    """Apply a runtime value to a list of argument values."""
    if isinstance(fn, PrimitiveFunction):
        return fn.apply(args)
    if isinstance(fn, LambdaFunction):
        if len(args) != len(fn.parameters):
            raise TypeError('Invalid arguments: %s expects %d argument(s) but got %d'
                            % (fn, len(fn.parameters), len(args)))
        frame = fn.env.copy()
        frame.update(zip(fn.parameters, args))
        return fn.body.eval(frame)
    raise TypeError('Invalid arguments: %s is not a function' % (fn,))


class Expr:
    """Base class for expression AST nodes."""

    def eval(self, env):
        raise NotImplementedError


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def __eq__(self, other):
        return isinstance(other, Literal) and self.value == other.value

    def __hash__(self):
        return hash(('Literal', self.value))

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return 'Literal(%r)' % (self.value,)


class Name(Expr):
    """A name reference. Evaluates to None if the name is not in env."""

    def __init__(self, string):
        self.string = string

    def __eq__(self, other):
        return isinstance(other, Name) and self.string == other.string

    def __hash__(self):
        return hash(('Name', self.string))

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return 'Name(%r)' % (self.string,)


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = operands

    def __eq__(self, other):
        return (isinstance(other, CallExpr) and self.operator == other.operator
                and self.operands == other.operands)

    def __hash__(self):
        return hash(('CallExpr', self.operator, tuple(self.operands)))

    def eval(self, env):
        fn = self.operator.eval(env)
        if fn is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        return apply_value(fn, args)

    def __repr__(self):
        return 'CallExpr(%r, %r)' % (self.operator, self.operands)


class LambdaExpr(Expr):
    """A lambda expression; evaluates to a closure over the current env."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def __eq__(self, other):
        return (isinstance(other, LambdaExpr) and self.parameters == other.parameters
                and self.body == other.body)

    def __hash__(self):
        return hash(('LambdaExpr', tuple(self.parameters), self.body))

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return 'LambdaExpr(%r, %r)' % (self.parameters, self.body)


def undefined_names(expr, env, bound=frozenset()):
    """Return the list of names used in expr that are neither in env nor bound by a lambda."""
    result = []
    if isinstance(expr, Name):
        if expr.string not in env and expr.string not in bound:
            result.append(expr.string)
    elif isinstance(expr, CallExpr):
        result.extend(undefined_names(expr.operator, env, bound))
        for operand in expr.operands:
            result.extend(undefined_names(operand, env, bound))
    elif isinstance(expr, LambdaExpr):
        result.extend(undefined_names(expr.body, env, bound | frozenset(expr.parameters)))
    return result


def _subtract(nums):
    if len(nums) == 1:
        return -nums[0]
    return functools.reduce(operator.sub, nums)


def _power(nums):
    return nums[0] ** nums[1]


_BUILTIN_SPECS = [
    ('+', lambda nums: sum(nums), 0, None),
    ('-', _subtract, 1, None),
    ('*', lambda nums: functools.reduce(operator.mul, nums, 1), 0, None),
    ('/', lambda nums: functools.reduce(operator.truediv, nums), 2, None),
    ('%', lambda nums: nums[0] % nums[1], 2, 2),
    ('floordiv', lambda nums: nums[0] // nums[1], 2, 2),
    ('pow', _power, 2, 2),
    ('neg', lambda nums: -nums[0], 1, 1),
    ('abs', lambda nums: abs(nums[0]), 1, 1),
    ('sqrt', lambda nums: math.sqrt(nums[0]), 1, 1),
    ('max', lambda nums: max(nums), 1, None),
    ('min', lambda nums: min(nums), 1, None),
    ('round', lambda nums: round(*nums), 1, 2),
    ('floor', lambda nums: math.floor(nums[0]), 1, 1),
    ('ceil', lambda nums: math.ceil(nums[0]), 1, 1),
    ('trunc', lambda nums: math.trunc(nums[0]), 1, 1),
    ('int', lambda nums: int(nums[0]), 1, 1),
    ('float', lambda nums: float(nums[0]), 1, 1),
]

# Word-style aliases for the built-ins.
_ALIAS_SPECS = [
    ('add', '+'),
    ('sub', '-'),
    ('mul', '*'),
    ('div', '/'),
    ('mod', '%'),
    ('quotient', 'floordiv'),
    ('modulo', '%'),
    ('negate', 'neg'),
]

global_env = {
    name: PrimitiveFunction(name, func, min_args, max_args)
    for name, func, min_args, max_args in _BUILTIN_SPECS
}

for _alias, _target in _ALIAS_SPECS:
    _spec = global_env[_target]
    global_env[_alias] = PrimitiveFunction(_alias, _spec.func, _spec.min_args, _spec.max_args)
