import atexit
import os
import shutil
import tempfile

# Keep test sessions/backups/logs out of the real mAgent folders (must run before `config` import).
if not os.environ.get("MAGENT_STATE_DIR"):
    _state = tempfile.mkdtemp(prefix="magent-test-state-")
    os.environ["MAGENT_STATE_DIR"] = _state
    atexit.register(shutil.rmtree, _state, True)
