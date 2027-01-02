"""The patterns of the modules, which are compiled only when they are used: a broken one would not stop the start."""

import re

from helpers import core

SAMPLE = 'class A { b() { return /x/ } }  # c\n"""d"""\nsg: e::f <g> ${h} `i`\n'


def test_each_pattern_compiles_and_the_functions_of_re_take_it():
    todo, patterns = [value for module in core().modules.values() for value in vars(module).values()], []
    while todo:
        value = todo.pop()
        if isinstance(value, re.Pattern):
            patterns.append(value)
        elif isinstance(value, dict):
            todo += value.values()
        elif isinstance(value, tuple):
            todo += value
    assert len(patterns) > 30
    for pattern in patterns:
        assert re.findall(pattern, SAMPLE) == re.compile(pattern.pattern, pattern.flags).findall(SAMPLE)
