"""Starts GoveeHome inside the macOS app."""

import os
import sys

# The app's Python can't see Homebrew's or the system's certificates: use the
# ones that come with it, or nothing on GitHub (updates, cloud lights) works.
try:
    import certifi
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
except ImportError:
    pass

# Finder used to add -psn_0_12345 when it opened an app; it isn't a command.
sys.argv = [a for a in sys.argv if not a.startswith("-psn_")]

from goveehome.__main__ import main  # noqa: E402

sys.exit(main())
