"""Logging configuration for the Knob library (CPython & MicroPython compatible)."""

try:
    import logging
    from logging.handlers import RotatingFileHandler
    _HAS_STDLIB_LOGGING = True
except ImportError:
    _HAS_STDLIB_LOGGING = False


class _SimpleLogger:
    """Minimal logger fallback for MicroPython."""

    def __init__(self, name="knob"):
        self.name = name

    def _log(self, level, msg, *args):
        if args:
            try:
                msg = msg % args
            except Exception:
                msg = str(msg) + " " + " ".join(str(a) for a in args)
        print("[%-8s] %s: %s" % (level, self.name, msg))

    def debug(self, msg, *args):
        self._log("DEBUG", msg, *args)

    def info(self, msg, *args):
        self._log("INFO", msg, *args)

    def warning(self, msg, *args):
        self._log("WARNING", msg, *args)

    def error(self, msg, *args):
        self._log("ERROR", msg, *args)


def setup_logger(name="knob", log_file="knob.log"):
    """Set up a logger with a 5KB rotating file handler on PC, or stdout on MicroPython.

    Args:
        name: Logger name (defaults to "knob").
        log_file: Path to the log file.

    Returns:
        Configured logger instance.
    """
    if not _HAS_STDLIB_LOGGING:
        return _SimpleLogger(name)

    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)

    if not any(isinstance(h, RotatingFileHandler) for h in logger.handlers):
        import os
        parent = os.path.dirname(log_file)
        if parent and not os.path.exists(parent):
            os.makedirs(parent)

        handler = RotatingFileHandler(
            filename=str(log_file),
            maxBytes=5 * 1024,
            backupCount=1,
            encoding="utf-8",
        )
        formatter = logging.Formatter(
            fmt="%(asctime)s [%(levelname)-8s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)

    return logger
