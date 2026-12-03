"""Migrate the cellml-discussion mailing list archive into a Google Group."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("cellml-discussion-migration")
except PackageNotFoundError:  # running from a source checkout without install
    __version__ = "0.0.0"
