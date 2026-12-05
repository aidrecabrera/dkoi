from typing import Any


def writable_attributes(generator: Any) -> frozenset[str] | None:
    """Attributes that a control or scenario may write, or None when a plugin generator does not say."""
    writable = getattr(generator, "writable", None)
    if writable is None:
        return None
    return frozenset(writable)


def check_writable(generator: Any, attribute: str) -> None:
    writable = writable_attributes(generator)
    if writable is not None and attribute not in writable:
        name = type(generator).__name__
        raise ValueError(
            f"{name} has no writable attribute '{attribute}'; writable attributes: {', '.join(sorted(writable))}"
        )
