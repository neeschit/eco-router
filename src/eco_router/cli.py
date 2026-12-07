import argparse
import sys
from pathlib import Path

from . import agents, cachetest, config, gateway, hook, install, keys, project as proj, run as runner, verify


def _proj(a) -> Path:
    return Path(a.project).resolve()


def _kv(items):
    out = {}
    for it in items or []:
        k, _, v = it.partition("=")
        out[k] = v
    return out


def cmd_config(a) -> int:
    text = config.render(_kv(a.upstream), a.region)
    if a.out:
        Path(a.out).write_text(text)
    else:
        sys.stdout.write(text)
    return 0


def cmd_switch(a) -> int:
    which = {"coder": "coder", "orch": "orch"}[a.cmd]
    explicit = a.value is not None
    value = None if a.value == "off" else a.value
    notice = None
    if which == "coder" and not explicit:
        value, why = proj.with_fallback(config.DEFAULT_CODER)
        if a.force:
            value = config.DEFAULT_CODER
        elif why:
            notice = proj.fallback_notice(config.DEFAULT_CODER, why)
    try:
        proj.apply(_proj(a), force=a.force, **{which: value})
    except proj.Refused as e:
        print(f"eco: {e}", file=sys.stderr)
        return 2
    if notice:
        print(notice, file=sys.stderr)
    return 0


def cmd_off(a) -> int:
    proj.apply(_proj(a), coder=None, orch=None)
    return 0


def cmd_status(a) -> int:
    import json
    p = _proj(a)
    effective, fallback = proj.effective_coder(p)
    w = proj.warning(p)
    print(json.dumps({**proj.state(p), "effective": effective, "fallback": fallback,
                      "verified": verify.status(), **({"warning": w} if w else {})}))
    return 0


def cmd_agents(a) -> int:
    names = a.agents.split(",") if a.agents else agents.DEFAULT_AGENTS
    return agents.sync(_proj(a), names, a.check)


def cmd_hook(a) -> int:
    out = hook.run(_proj(a))
    if out:
        print(out)
    return 0


def cmd_cache_test(a) -> int:
    import json
    headers = dict(h.split(":", 1) for h in (a.header or []))
    headers = {k.strip(): v.strip() for k, v in headers.items()}
    price = [float(x) for x in a.price.split(",")] if a.price else None
    try:
        rep = cachetest.run(a.base_url, a.model, a.api, a.calls, a.prefix_tokens, a.min_hit_rate,
                            a.api_key, headers, price, a.pattern)
    except RuntimeError as e:
        print(f"eco: {e}", file=sys.stderr)
        return 2
    if a.record:
        verify.record(a.record, rep)
    print(json.dumps(rep, indent=2))
    return 0 if rep["passed"] else 1


def cmd_gateway(a) -> int:
    if a.action == "start":
        return gateway.start(a.port, Path(a.config) if a.config else None)
    return gateway.stop(a.port) if a.action == "stop" else gateway.status(a.port)


def cmd_verify(a) -> int:
    base = a.base_url or f"http://127.0.0.1:{a.port}"
    if not a.no_start and not a.base_url:
        rc = gateway.start(a.port, None)
        if rc:
            return rc
    headers = {"x-litellm-tags": a.backend, "x-litellm-api-key": "Bearer sk-eco-local"}
    try:
        rep = cachetest.run(base, "eco-medium", "anthropic", 5, 4000, 0.8, "sk-eco-local", headers,
                            list(verify.PRICES[a.backend]), "growing")
    except RuntimeError as e:
        print(f"eco: {e}\n  is the gateway running? start it with `eco up`", file=sys.stderr)
        return 2
    verify.record(a.backend, rep)
    for i, c in enumerate(rep["calls"], 1):
        print(f"  call {i}: new {c['input_tokens']:>6}  cached {c['cache_read']:>6}  written {c['cache_write']:>6}")
    verdict = "PASS" if rep["passed"] else "FAIL"
    print(f"{a.backend} via eco-medium (growing conversation): hit rate {rep['hit_rate']:.0%} "
          f"(need {rep['min_hit_rate']:.0%}) {verdict}  cost ${rep['cost_usd']:.4f}")
    if rep["passed"]:
        print(f"{a.backend} is verified for {verify.MAX_AGE_DAYS} days: `eco coder {a.backend} -p <project>`")
    return 0 if rep["passed"] else 1


def cmd_up(a) -> int:
    rc = gateway.start(a.port, Path(a.config) if a.config else None)
    if rc:
        return rc
    hints = {"ergo": "no key; run `eco keys create`",
             "deepseek": f"no key; add DEEPSEEK_API_KEY to {gateway.env_file()}"}
    for backend, ok in gateway.key_report().items():
        print(f"  {backend}: " + ("ready" if ok else hints[backend]))
    if verify.problem(config.DEFAULT_CODER) is None:
        print("  next: `eco coder -p <project>`")
    else:
        print(f"  next: `eco verify {config.DEFAULT_CODER}`, then `eco coder -p <project>`")
    return 0


def cmd_down(a) -> int:
    return gateway.stop(a.port)


def cmd_keys(a) -> int:
    if a.action == "create":
        return keys.create(a.user, a.days, a.managed_policy, a.yes, a.dry_run)
    if a.action == "list":
        return keys.listing(a.user)
    return keys.revoke(a.yes, a.id, a.user)


def cmd_install(a) -> int:
    return install.shared(_proj(a)) if a.shared else install.user()


def cmd_run(a) -> int:
    brief = Path(a.brief_file).read_text() if a.brief_file else a.brief
    if not brief:
        print("eco: give --brief or --brief-file", file=sys.stderr)
        return 2
    return runner.run(_proj(a), a.agent, brief, a.permission_mode, a.allowed_tools)


def build_parser():
    p = argparse.ArgumentParser(prog="eco")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, project=True):
        s = sub.add_parser(name)
        s.set_defaults(fn=fn)
        if project:
            s.add_argument("-p", "--project", default=".")
        return s

    s = add("config", cmd_config, project=False)
    s.add_argument("--out")
    s.add_argument("--upstream", action="append")
    s.add_argument("--region", help="Bedrock region for Ergo (default us-east-1, or $ECO_BEDROCK_REGION)")
    for name in ("coder", "orch"):
        s = add(name, cmd_switch)
        if name == "coder":
            s.add_argument("value", nargs="?")
        else:
            s.add_argument("value")
        s.add_argument("--force", action="store_true", help="skip the cache-verification gate")
    s = add("agents", cmd_agents)
    s.add_argument("action", choices=["sync"])
    s.add_argument("--agents")
    s.add_argument("--check", action="store_true")
    s = add("hook", cmd_hook)
    s.add_argument("event", choices=["session-start"])
    s = sub.add_parser("cache-test")
    s.set_defaults(fn=cmd_cache_test)
    s.add_argument("--base-url", required=True)
    s.add_argument("--model", required=True)
    s.add_argument("--api", choices=["anthropic", "openai"], default="anthropic")
    s.add_argument("--calls", type=int, default=4)
    s.add_argument("--prefix-tokens", type=int, default=2000)
    s.add_argument("--min-hit-rate", type=float, default=0.8)
    s.add_argument("--api-key", default="sk-eco-local")
    s.add_argument("--header", action="append")
    s.add_argument("--pattern", choices=["fixed", "growing"], default="fixed")
    s.add_argument("--record", choices=config.BACKENDS, help="record pass/fail in the verification ledger")
    s.add_argument("--price", help="USD per 1M tokens: input,output,cache_read,cache_write")
    s = add("gateway", cmd_gateway, project=False)
    s.add_argument("action", choices=["start", "stop", "status"])
    s.add_argument("--port", type=int, default=4000)
    s.add_argument("--config")
    for name, fn in (("up", cmd_up), ("down", cmd_down)):
        s = add(name, fn, project=False)
        s.add_argument("--port", type=int, default=4000)
        if name == "up":
            s.add_argument("--config")
    s = add("verify", cmd_verify, project=False)
    s.add_argument("backend", choices=["ergo", "deepseek"])
    s.add_argument("--port", type=int, default=4000)
    s.add_argument("--base-url", help="test a gateway at this URL instead of the local one")
    s.add_argument("--no-start", action="store_true", help="do not start the gateway if it is down")
    s = add("keys", cmd_keys, project=False)
    s.add_argument("action", choices=["create", "revoke", "list"])
    s.add_argument("--id", help="revoke this credential id (see `eco keys list`)")
    s.add_argument("--user", default=keys.DEFAULT_USER)
    s.add_argument("--days", type=int, default=30)
    s.add_argument("--managed-policy", action="store_true", help="attach AmazonBedrockLimitedAccess instead of the ergo-scoped inline policy")
    s.add_argument("--yes", action="store_true")
    s.add_argument("--dry-run", action="store_true")
    s = add("install", cmd_install)
    s.add_argument("--shared", action="store_true",
                   help="write .claude/settings.json so opening the project prompts users to install")
    s = add("run", cmd_run)
    s.add_argument("agent", help="eco-team agent, e.g. coder, engine-coder, test-coder")
    s.add_argument("--brief")
    s.add_argument("--brief-file")
    s.add_argument("--permission-mode", default="acceptEdits")
    s.add_argument("--allowed-tools", default="Bash Read Edit Write")
    add("off", cmd_off)
    add("status", cmd_status)
    return p


def main(argv: list[str]) -> int:
    try:
        a = build_parser().parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 2
    return a.fn(a)


def entry() -> None:
    sys.exit(main(sys.argv[1:]))
