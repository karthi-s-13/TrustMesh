import os

os.environ.setdefault("USE_IN_MEMORY_STORE", "true")
os.environ.setdefault("FORCE_HEURISTIC_VERIFY", "true")

from trustmesh.config import get_settings
from trustmesh.scoring.session_store import reset_session_store_for_tests

get_settings.cache_clear()
reset_session_store_for_tests()
