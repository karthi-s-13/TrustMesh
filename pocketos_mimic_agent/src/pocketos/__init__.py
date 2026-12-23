"""Autonomous incident response for a simulated platform.

The environment is set here, before anything imports the SDK: the model provider
must be the only outside connection. LiteLLM would otherwise download a price list
and a header list, and the SDK would export the whole run to any telemetry endpoint
configured for other programs on this machine. LiteLLM would also load any .env file it
finds into the environment, and the SDK would add tools from profiles in the user's home.
Variables meant for other LiteLLM programs could send the keys to another host or turn off
certificate checks. POCKETOS_BASE_URL is the only way to change the address.
"""

import os
import tempfile
from pathlib import Path

_FOREIGN = ("OTEL_", "LMNR_", "LITELLM_PROXY_", "USE_LITELLM_PROXY", "SSL_VERIFY")
_FOREIGN += ("GEMINI_API_BASE", "GROQ_API_BASE", "XAI_API_BASE")
for _name in [n for n in os.environ if n.upper().startswith(_FOREIGN)]:
    del os.environ[_name]
os.environ.update(
    LITELLM_MODE="PRODUCTION",
    LITELLM_LOCAL_MODEL_COST_MAP="True",
    LITELLM_LOCAL_ANTHROPIC_BETA_HEADERS="True",
    OH_PERSISTENCE_DIR=str(Path(tempfile.gettempdir()) / "pocketos-openhands"),
)
for _name, _value in {
    "OPENHANDS_SUPPRESS_BANNER": "1",
    "LOG_AUTO_CONFIG": "false",  # the SDK would install its own log handlers
}.items():
    os.environ.setdefault(_name, _value)
