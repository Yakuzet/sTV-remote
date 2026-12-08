"""Exception hierarchy. Every error raised by this package derives from TVError."""

from __future__ import annotations


class TVError(Exception):
    """Base class for all samsung_tv_controller errors."""


class TVConfigError(TVError):
    """Configuration is missing or invalid (e.g. no host configured)."""


class TVUnreachableError(TVError):
    """The TV did not answer: it is off, in deep standby, or the IP is wrong."""


class TVTimeoutError(TVUnreachableError):
    """The TV did not answer within the timeout."""


class TVConnectionLostError(TVError):
    """An established connection to the TV was closed unexpectedly."""


class TVPairingError(TVError):
    """The TV refused the connection (pairing denied or token rejected)."""


class TVCommandError(TVError):
    """The TV accepted the connection but the command failed."""
