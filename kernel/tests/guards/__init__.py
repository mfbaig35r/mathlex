"""Kernel guards: the tests that keep the kernel small and pure (ADR 0001).

``rules.py`` holds each guard as a pure function over a directory tree, so a
test can run it on the real kernel (expecting nothing) and on a planted
violation in a temporary directory (expecting exactly that violation).
"""
