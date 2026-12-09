"""brig: the Brigadeiro backend. One command line for check evidence, cards, ticket state and the Kitchen.

Standard library only, Python 3.9 and up. Nothing personal lives in this package: every path and
name comes from the config file (see config.example.json).
"""
__version__ = "0.1.0"
CONTRACT = 1  # version of the JSON shapes other programs read: the kitchen output and state.json


class BrigError(Exception):
    """A problem to report in one line, without a traceback."""
