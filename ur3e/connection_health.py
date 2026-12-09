"""Read-channel health; no command or automatic motion recovery."""
class RTDETransientError(RuntimeError):
    """Read transport/freshness failure. Retry only at a clean pre-command boundary."""


def receive_fault(rr, message):
    mark = getattr(rr, 'mark_fault', None)
    if callable(mark):
        mark(message)
    raise RTDETransientError(message)
