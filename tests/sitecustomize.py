"""Disable Python bytecode cache creation when tests are launched directly."""
import sys

sys.dont_write_bytecode = True
