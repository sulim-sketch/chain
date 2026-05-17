from supply_chain_circuit_finder import __version__


def test_version_is_semverish() -> None:
    assert __version__
    parts = __version__.split(".")
    assert len(parts) >= 2
