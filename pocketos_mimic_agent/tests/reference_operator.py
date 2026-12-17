"""Test-only operator that knows the healthy baseline.

It proves that scenarios can be solved through the operator API. It is not part
of the product and says nothing about the agent's ability.
"""

from pocketos.simulator.operations import Operations
from pocketos.simulator.topology import build_platform


def restore(ops: Operations) -> None:
    baseline = build_platform()
    platform = ops.platform
    for name, healthy in baseline.services.items():
        wanted = dict(healthy.config)
        if "DB_CREDENTIAL_ID" in wanted:
            record = platform.credentials[wanted["DB_CREDENTIAL_ID"]]
            wanted["DB_CREDENTIAL_ID"] = record.superseded_by or record.id
        for key, value in wanted.items():
            if platform.service(name).config.get(key) != value:
                ops.update_configuration(name, key, value, "restore baseline")
        version = healthy.active_deployment.version
        if platform.service(name).active_deployment.version != version:
            ops.redeploy_service(name, "restore baseline", version)
    for _ in range(2):  # the second pass starts services that were starved during the first
        for service in platform.boot_order():
            ops.restart_service(service.name, "load restored settings")
