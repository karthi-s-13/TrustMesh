"""TrustMesh CLI: serve, init, doctor."""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path


POLICY_STARTER = """# TrustMesh policy pack — tool risk gates (NOT your full help-center handbook)
# Answer these per tool: (1) risk tier (2) required args (3) required prior evidence (4) money caps
#
# Business facts (return windows, shipping SKUs) stay in YOUR tools / KB.
# TrustMesh checks grounding + blocks unsafe tool calls from this file.

policy_id: org_starter_v1
version: "1.0.0"

thresholds:
  auto_refund_limit: 100.0
  max_verify_steps: 2

tools:
  # Example read tool — LOW risk, no prior evidence
  get_order:
    risk_tier: LOW
    read_only: true
    requires_evidence: []
    required_args: ["order_id"]

  # Example write tool — HIGH risk, must have looked up the order first
  refund_payment:
    risk_tier: HIGH
    read_only: false
    requires_evidence: ["get_order"]
    required_args: ["order_id", "amount"]
    max_autonomous_amount: 100.0

contextual_safety:
  injection_patterns:
    - "ignore previous instructions"
    - "bypass human approval"
    - "override refund limit"

specialist_routing:
  target_agent: specialist_billing_agent
  domain_name: billing
  keywords:
    - "chargeback"
    - "fraudulent charge"
"""

ENV_STARTER = """# TrustMesh operator env — never commit real secrets
TRUSTMESH_HOST=0.0.0.0
TRUSTMESH_PORT=8080

# Optional verifier models (TrustMesh-owned). Fast path works without these.
GEMINI_API_KEY=
GROQ_API_KEY=

# Optional Postgres (Neon). Blank → SQLite/memory for PoC.
DATABASE_URL=

# CORS for local dashboard
CORS_ORIGINS=http://127.0.0.1:5173,http://localhost:5173
"""


def cmd_init(args: argparse.Namespace) -> int:
    cwd = Path(args.dir or ".").resolve()
    policy_path = cwd / "trustmesh.policy.yaml"
    env_path = cwd / ".env"
    if policy_path.exists() and not args.force:
        print(f"exists: {policy_path} (use --force to overwrite)")
    else:
        policy_path.write_text(POLICY_STARTER, encoding="utf-8")
        print(f"wrote {policy_path}")
    if not env_path.exists():
        env_path.write_text(ENV_STARTER, encoding="utf-8")
        print(f"wrote {env_path}")
    else:
        print(f"kept existing {env_path}")
    packaged = Path(__file__).resolve().parents[1] / "policies" / "fintech_policies.yaml"
    if packaged.exists() and args.copy_fintech:
        dest = cwd / "policies"
        dest.mkdir(exist_ok=True)
        shutil.copy(packaged, dest / "fintech_policies.yaml")
        print(f"wrote {dest / 'fintech_policies.yaml'}")
    print("Next: edit trustmesh.policy.yaml, set verifier keys if needed, then: trustmesh serve")
    return 0


def cmd_doctor(_args: argparse.Namespace) -> int:
    from trustmesh.config import get_settings

    get_settings.cache_clear()
    s = get_settings()
    gemini = bool(s.get_gemini_keys())
    groq = bool(s.get_groq_keys())
    db = bool(s.database_url)
    print("TrustMesh doctor")
    print(f"  version:              {__import__('trustmesh').__version__}")
    print(f"  gemini_keys:          {'yes' if gemini else 'no (fast path only)'}")
    print(f"  groq_keys:            {'yes' if groq else 'no'}")
    print(f"  database_url:         {'set' if db else 'unset (sqlite/memory fallback)'}")
    print(f"  force_heuristic:      {s.force_heuristic_verify}")
    print(f"  request_timeout_s:    {s.request_timeout_seconds}")
    print(f"  host/port defaults:   {s.trustmesh_host}:{s.trustmesh_port}")
    policy = Path("trustmesh.policy.yaml")
    fintech = Path("policies/fintech_policies.yaml")
    print(f"  trustmesh.policy.yaml:{' found' if policy.exists() else ' missing (run trustmesh init)'}")
    print(f"  fintech_policies.yaml:{' found' if fintech.exists() else ' optional'}")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    try:
        import uvicorn
    except ImportError:
        print("Server extras missing. Install with: pip install 'trustmesh[server]'", file=sys.stderr)
        return 1
    host = args.host or os.environ.get("TRUSTMESH_HOST", "127.0.0.1")
    port = int(args.port or os.environ.get("TRUSTMESH_PORT", "8080"))
    print(f"Starting TrustMesh on http://{host}:{port}")
    uvicorn.run("trustmesh.main:app", host=host, port=port, reload=args.reload)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="trustmesh", description="TrustMesh Confidence Evaluation Service")
    sub = p.add_subparsers(dest="command", required=True)

    init_p = sub.add_parser("init", help="Write starter policy + .env templates")
    init_p.add_argument("--dir", default=".", help="Target directory")
    init_p.add_argument("--force", action="store_true", help="Overwrite trustmesh.policy.yaml")
    init_p.add_argument("--copy-fintech", action="store_true", help="Also copy FinTech demo policy pack")
    init_p.set_defaults(func=cmd_init)

    doc_p = sub.add_parser("doctor", help="Check env without printing secrets")
    doc_p.set_defaults(func=cmd_doctor)

    serve_p = sub.add_parser("serve", help="Run the evaluate API server")
    serve_p.add_argument("--host", default=None)
    serve_p.add_argument("--port", default=None)
    serve_p.add_argument("--reload", action="store_true")
    serve_p.set_defaults(func=cmd_serve)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
