"""`eco keys`: create/revoke a Bedrock long-term API key via the aws CLI. Tested against a fake `aws`."""
import json
import os
import stat
import textwrap

import pytest

SECRET = "ABSK-secret-value-1234567890"

FAKE_AWS = textwrap.dedent('''\
    #!/usr/bin/env python3
    import json, os, sys
    args = sys.argv[1:]
    with open(os.environ["FAKE_AWS_LOG"], "a") as f:
        f.write(json.dumps(args) + "\\n")
    if os.environ.get("FAKE_AWS_FAIL") in args:
        print("An error occurred (AccessDenied)", file=sys.stderr); sys.exit(254)
    if args[:2] == ["iam", "get-user"]:
        if os.environ.get("FAKE_AWS_USER_EXISTS") == "1":
            print(json.dumps({"User": {"UserName": "x"}})); sys.exit(0)
        print("An error occurred (NoSuchEntity)", file=sys.stderr); sys.exit(254)
    if args[:2] == ["iam", "create-service-specific-credential"]:
        cred = {"ServiceName": "bedrock.amazonaws.com", "ServiceCredentialAlias": "bedrock-eco-router-at-1",
                "ServiceSpecificCredentialId": "ACCA123", "UserName": "bedrock-eco-router", "Status": "Active",
                "ExpirationDate": "2027-01-05T00:00:00Z"}
        if os.environ.get("FAKE_AWS_SHAPE") != "nosecret":
            cred["ServiceCredentialSecret"] = "%s"
        print(json.dumps({"ServiceSpecificCredential": cred}))
    elif args[:2] == ["iam", "list-service-specific-credentials"]:
        print(json.dumps({"ServiceSpecificCredentials": [{"ServiceSpecificCredentialId": "ACCA999", "Status": "Active",
              "ServiceCredentialAlias": "bedrock-eco-router-at-1", "ExpirationDate": "2027-01-05T00:00:00Z"}]}))
    else:
        print("{}")
''' % SECRET)


@pytest.fixture
def aws(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"; bin_dir.mkdir()
    exe = bin_dir / "aws"; exe.write_text(FAKE_AWS); exe.chmod(0o755)
    log, envf = tmp_path / "aws.log", tmp_path / "cfg" / "env"
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_AWS_LOG", str(log))
    monkeypatch.setenv("ECO_ENV_FILE", str(envf))
    for v in ("FAKE_AWS_FAIL", "FAKE_AWS_USER_EXISTS", "FAKE_AWS_SHAPE"): monkeypatch.delenv(v, raising=False)
    class A:
        def calls(self): return [json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []
        env_file = envf
    return A()


def test_create_runs_the_expected_aws_calls(eco, aws):
    rc, out, err = eco("keys", "create", "--yes", "--days", 30)
    assert rc == 0, err
    c = aws.calls()
    verbs = [a[1] for a in c]
    assert verbs == ["get-user", "create-user", "put-user-policy", "create-service-specific-credential"]
    cred = c[-1]
    assert cred[cred.index("--service-name") + 1] == "bedrock.amazonaws.com"
    assert cred[cred.index("--credential-age-days") + 1] == "30"
    assert cred[cred.index("--user-name") + 1] == "bedrock-eco-router"


def test_existing_user_is_not_recreated(eco, aws, monkeypatch):
    monkeypatch.setenv("FAKE_AWS_USER_EXISTS", "1")
    assert eco("keys", "create", "--yes")[0] == 0
    assert "create-user" not in [a[1] for a in aws.calls()]


def test_inline_policy_is_scoped_to_ergo(eco, aws):
    eco("keys", "create", "--yes")
    put = next(a for a in aws.calls() if a[1] == "put-user-policy")
    doc = json.loads(put[put.index("--policy-document") + 1])
    text = json.dumps(doc)
    assert "global.amazon.ergo-1.0" in text and "us.amazon.ergo-1.0" in text and "amazon.ergo-1.0" in text
    assert "bedrock:InvokeModel" in text and "bedrock:CallWithBearerToken" in text
    actions = [a for st in doc["Statement"] for a in ([st["Action"]] if isinstance(st["Action"], str) else st["Action"])]
    assert "bedrock:*" not in actions and sorted(actions) == [
        "bedrock:CallWithBearerToken", "bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
    assert "AmazonBedrockLimitedAccess" not in text


def test_managed_policy_option(eco, aws):
    eco("keys", "create", "--yes", "--managed-policy")
    attach = next(a for a in aws.calls() if a[1] == "attach-user-policy")
    assert attach[-1] == "arn:aws:iam::aws:policy/AmazonBedrockLimitedAccess"
    assert "put-user-policy" not in [a[1] for a in aws.calls()]


def test_secret_goes_to_a_private_file_and_never_to_output(eco, aws, capsys):
    rc, out, err = eco("keys", "create", "--yes")
    assert SECRET not in out and SECRET not in err
    assert f"AWS_BEARER_TOKEN_BEDROCK={SECRET}" in aws.env_file.read_text()
    assert stat.S_IMODE(aws.env_file.stat().st_mode) == 0o600
    assert "ACCA123" in out and str(aws.env_file) in out


def test_existing_env_lines_are_kept_and_the_key_is_replaced(eco, aws):
    aws.env_file.parent.mkdir(parents=True)
    aws.env_file.write_text("DEEPSEEK_API_KEY=keep-me\nAWS_BEARER_TOKEN_BEDROCK=old\n")
    eco("keys", "create", "--yes")
    lines = aws.env_file.read_text().splitlines()
    assert "DEEPSEEK_API_KEY=keep-me" in lines
    assert [l for l in lines if l.startswith("AWS_BEARER_TOKEN_BEDROCK=")] == [f"AWS_BEARER_TOKEN_BEDROCK={SECRET}"]


def test_dry_run_changes_nothing(eco, aws):
    rc, out, _ = eco("keys", "create", "--dry-run")
    assert rc == 0 and aws.calls() == [] and not aws.env_file.exists()
    assert "create-service-specific-credential" in out and "bedrock-eco-router" in out


def test_without_yes_it_asks_and_declining_does_nothing(eco, aws, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda *_: "n")
    rc, _, _ = eco("keys", "create")
    assert rc == 1 and aws.calls() == []


def test_aws_failure_leaves_env_untouched(eco, aws, monkeypatch):
    monkeypatch.setenv("FAKE_AWS_FAIL", "create-service-specific-credential")
    rc, _, err = eco("keys", "create", "--yes")
    assert rc == 1 and "AccessDenied" in err and not aws.env_file.exists()


def test_missing_aws_cli_is_a_clear_error(eco, tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    rc, _, err = eco("keys", "create", "--yes")
    assert rc == 2 and "aws" in err


def test_revoke_deletes_the_recorded_credential(eco, aws):
    eco("keys", "create", "--yes")
    assert eco("keys", "revoke", "--yes")[0] == 0
    d = aws.calls()[-1]
    assert d[1] == "delete-service-specific-credential"
    assert d[d.index("--service-specific-credential-id") + 1] == "ACCA123"


def test_revoke_without_a_recorded_key_fails_clearly(eco, aws):
    rc, _, err = eco("keys", "revoke", "--yes")
    assert rc == 2 and "no recorded key" in err


def test_response_without_a_secret_field_does_not_crash_and_keeps_the_id(eco, aws, monkeypatch):
    monkeypatch.setenv("FAKE_AWS_SHAPE", "nosecret")
    rc, out, err = eco("keys", "create", "--yes")
    assert rc == 1 and "Traceback" not in err
    assert "ACCA123" in err and "ServiceCredentialSecret" in err and "eco keys revoke" in err
    assert not aws.env_file.exists()
    assert eco("keys", "revoke", "--yes")[0] == 0                       # the id was recorded, so it can be deleted
    assert aws.calls()[-1][aws.calls()[-1].index("--service-specific-credential-id") + 1] == "ACCA123"


def test_list_shows_ids_without_secrets(eco, aws):
    rc, out, _ = eco("keys", "list")
    assert rc == 0 and "ACCA999" in out and "Active" in out and "2027-01-05" in out
    c = aws.calls()[-1]
    assert c[1] == "list-service-specific-credentials" and c[c.index("--service-name") + 1] == "bedrock.amazonaws.com"
    assert SECRET not in out


def test_revoke_by_id_needs_no_record(eco, aws):
    rc, out, _ = eco("keys", "revoke", "--id", "ACCA999", "--yes")
    assert rc == 0
    d = aws.calls()[-1]
    assert d[1] == "delete-service-specific-credential"
    assert d[d.index("--service-specific-credential-id") + 1] == "ACCA999"
    assert d[d.index("--user-name") + 1] == "bedrock-eco-router"
