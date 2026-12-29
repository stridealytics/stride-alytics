"""The AI layer: advisory only.

It may read from the rest of the app. Nothing else may import it, apart from the two lines that
register its route and its table (enforced by tests/ai/test_isolation.py).
"""
