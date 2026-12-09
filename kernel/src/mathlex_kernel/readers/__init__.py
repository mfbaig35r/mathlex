"""Readers: one module per format, each turning bytes into the document model.

Each reader is specified in ``kernel/spec/readers/<format>.md`` and has its
own line budget (ADR 0001, ADR 0004). No reader imports another.
"""
