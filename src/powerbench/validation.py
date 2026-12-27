"""Explicit numerical input checks; no silent state clipping."""

import math


def finite(name, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f'{name} must be a finite number')
    return value


def positive(name, value):
    finite(name, value)
    if value <= 0:
        raise ValueError(f'{name} must be positive')
    return value


def soc_value(name, value):
    finite(name, value)
    if not 0 <= value <= 1:
        raise ValueError(f'{name} outside SOC domain [0, 1]')
    return value
