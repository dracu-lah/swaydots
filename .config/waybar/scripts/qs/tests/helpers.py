import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))


def fx(name):
    with open(os.path.join(HERE, "fixtures", name)) as f:
        return f.read()
