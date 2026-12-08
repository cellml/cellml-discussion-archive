"""Export the cellml-discussion mailing list archive as a static web archive."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("cellml-discussion-migration")
except PackageNotFoundError:  # running from a source checkout without install
    __version__ = "0.0.0"
