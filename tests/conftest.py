"""Keep test-generated artifacts out of the repository's run store."""
import os
import tempfile

os.environ.setdefault("POWERCUT_HOME", tempfile.mkdtemp(prefix="powercut-tests-"))
