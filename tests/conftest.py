import pytest

pytest_plugins = ["tests.helpers.workspace"]


@pytest.fixture(autouse=True)
def _fresh_advisory_cache():
    """`extensions.advisory_base` keeps its result by workspace while `datasets/` does not
    change; a test that replaces the activation of a domain must not get the result of
    another test."""
    from domain import extensions

    extensions._advisory_cache.clear()
    yield
