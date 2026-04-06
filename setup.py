"""
setup.py shim for compatibility with older pip versions that don't support
PEP 660 editable installs via pyproject.toml alone.
"""
from setuptools import setup

setup()
