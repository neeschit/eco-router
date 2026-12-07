"""Create/revoke a Bedrock long-term API key with the aws CLI. The secret goes straight to a private
env file; it is never printed or logged."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import gateway

VAR = "AWS_BEARER_TOKEN_BEDROCK"
DEFAULT_USER = "bedrock-eco-router"
MANAGED = "arn:aws:iam::aws:policy/AmazonBedrockLimitedAccess"
ERGO_ARNS = ["arn:aws:bedrock:*:*:inference-profile/global.amazon.ergo-1.0",
             "arn:aws:bedrock:*:*:inference-profile/us.amazon.ergo-1.0",
             "arn:aws:bedrock:*::foundation-model/amazon.ergo-1.0"]


def policy_doc() -> str:
    return json.dumps({"Version": "2012-10-17", "Statement": [
        {"Sid": "InvokeErgo", "Effect": "Allow",
         "Action": ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"], "Resource": ERGO_ARNS},
        {"Sid": "UseBearerToken", "Effect": "Allow", "Action": "bedrock:CallWithBearerToken", "Resource": "*"}]})


def _record() -> Path:
    return gateway.home() / "key.json"


def _confirm(prompt: str) -> bool:
    try:
        return input(prompt + " [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def _aws(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(["aws", *args], capture_output=True, text=True)


def _write_env(value: str | None) -> Path:
    p = gateway.env_file()
    p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    lines = [l for l in (p.read_text().splitlines() if p.exists() else []) if not l.startswith(f"{VAR}=")]
    if value is not None:
        lines.append(f"{VAR}={value}")
    tmp = p.with_name(p.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write("\n".join(lines) + ("\n" if lines else ""))
    os.replace(tmp, p)
    return p


def create(user: str, days: int, managed: bool, yes: bool, dry_run: bool) -> int:
    policy = (["iam", "attach-user-policy", "--user-name", user, "--policy-arn", MANAGED] if managed else
              ["iam", "put-user-policy", "--user-name", user, "--policy-name", "eco-router-ergo",
               "--policy-document", policy_doc()])
    steps = [["iam", "get-user", "--user-name", user], ["iam", "create-user", "--user-name", user], policy,
             ["iam", "create-service-specific-credential", "--user-name", user,
              "--service-name", "bedrock.amazonaws.com", "--credential-age-days", str(days)]]
    print(f"Plan: IAM user {user!r} (created if missing), "
          f"{'managed AmazonBedrockLimitedAccess' if managed else 'inline policy scoped to ergo-1.0'}, "
          f"then a Bedrock API key valid {days} days.")
    for s in steps:
        print("  aws " + " ".join(s[:2] + [x if len(x) < 60 else "<json>" for x in s[2:]]))
    if dry_run:
        return 0
    if not shutil.which("aws"):
        print("eco: the aws CLI was not found on PATH; install it and run `aws configure`", file=sys.stderr)
        return 2
    if not (yes or _confirm("Create these in your AWS account?")):
        print("cancelled")
        return 1
    probe = _aws(steps[0][:])
    if probe.returncode != 0:
        if "NoSuchEntity" not in probe.stderr:
            print(f"eco: {probe.stderr.strip()}", file=sys.stderr)
            return 1
        r = _aws(steps[1])
        if r.returncode != 0:
            print(f"eco: {r.stderr.strip()}", file=sys.stderr)
            return 1
    for s in steps[2:]:
        r = _aws(s)
        if r.returncode != 0:
            print(f"eco: {r.stderr.strip()}", file=sys.stderr)
            return 1
    try:
        data = json.loads(r.stdout)
        cred = data.get("ServiceSpecificCredential", data)
        cred_id = cred["ServiceSpecificCredentialId"]
    except (ValueError, KeyError, AttributeError):
        print("eco: the key may have been created, but the aws response was not understood; run `eco keys list`",
              file=sys.stderr)
        return 1
    # Record the id first: the secret is returned only once, so if anything below fails the key must stay deletable.
    _record().write_text(json.dumps({"user": user, "id": cred_id, "expires": cred.get("ExpirationDate")}) + "\n")
    secret = cred.get("ServiceCredentialSecret")
    if not secret:
        print(f"eco: key {cred_id} was created but the response had no ServiceCredentialSecret "
              f"(fields: {', '.join(sorted(cred))}); AWS returns the secret only once. "
              "Run `eco keys revoke` and create again.", file=sys.stderr)
        return 1
    path = _write_env(secret)
    print(f"Created key {cred_id} (expires {cred.get('ExpirationDate', 'n/a')}). "
          f"Saved to {path} (mode 600); the secret is not shown.")
    return 0


def listing(user: str) -> int:
    if not shutil.which("aws"):
        print("eco: the aws CLI was not found on PATH", file=sys.stderr)
        return 2
    r = _aws(["iam", "list-service-specific-credentials", "--user-name", user,
              "--service-name", "bedrock.amazonaws.com"])
    if r.returncode != 0:
        print(f"eco: {r.stderr.strip()}", file=sys.stderr)
        return 1
    rows = json.loads(r.stdout).get("ServiceSpecificCredentials", [])
    for c in rows:
        print(f"{c['ServiceSpecificCredentialId']}  {c.get('Status', '?')}  expires {c.get('ExpirationDate', 'never')}  "
              f"{c.get('ServiceCredentialAlias', '')}")
    if not rows:
        print(f"no Bedrock keys for IAM user {user}")
    return 0


def revoke(yes: bool, cred_id: str | None = None, user: str = DEFAULT_USER) -> int:
    if cred_id:
        rec = {"id": cred_id, "user": user}
    elif not _record().exists():
        print("eco: no recorded key to revoke; use `eco keys list` and `eco keys revoke --id <id>`", file=sys.stderr)
        return 2
    else:
        rec = json.loads(_record().read_text())
    if not shutil.which("aws"):
        print("eco: the aws CLI was not found on PATH", file=sys.stderr)
        return 2
    if not (yes or _confirm(f"Delete key {rec['id']} of IAM user {rec['user']}?")):
        print("cancelled")
        return 1
    r = _aws(["iam", "delete-service-specific-credential", "--user-name", rec["user"],
              "--service-specific-credential-id", rec["id"]])
    if r.returncode != 0:
        print(f"eco: {r.stderr.strip()}", file=sys.stderr)
        return 1
    if not cred_id:
        _write_env(None)
        _record().unlink()
    print(f"Deleted key {rec['id']} and removed it from {gateway.env_file()}")
    return 0
