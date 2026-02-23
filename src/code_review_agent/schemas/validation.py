"""Schema validation layer with single-retry semantics.

Every agent output passes through ``validate_with_retry`` which:
1. Attempts to validate the data against the Pydantic model.
2. On failure, logs a warning and retries validation once.
3. On second failure, logs an error and raises ``ValidationError``.
"""

from __future__ import annotations

import logging
from typing import TypeVar

from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


def validate_with_retry(
    model_cls: type[T],
    data: dict,
    *,
    context: str = "",
) -> T:
    """Validate *data* against *model_cls*, retrying once on failure.

    Args:
        model_cls: The Pydantic model class to validate against.
        data: Raw dict to validate.
        context: Optional label included in log messages (e.g. function name).

    Returns:
        A validated instance of *model_cls*.

    Raises:
        ValidationError: If validation fails on both attempts.
    """
    tag = f" [{context}]" if context else ""

    for attempt in range(2):
        try:
            return model_cls.model_validate(data)
        except ValidationError as exc:
            if attempt == 0:
                logger.warning(
                    "Schema validation failed for %s%s (%d error(s)), retrying",
                    model_cls.__name__,
                    tag,
                    exc.error_count(),
                )
                continue
            logger.error(
                "Schema validation failed for %s%s on retry: %s",
                model_cls.__name__,
                tag,
                exc,
            )
            raise

    raise AssertionError("unreachable")
