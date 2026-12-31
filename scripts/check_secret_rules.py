"""Prove the secret scanner still detects the credentials this repo can leak.

A clean `gitleaks` run and a broken one look identical from the outside. The
repo is expected to stay clean forever, so a passing scan carries almost no
information on its own: a typo in `.gitleaks.toml`, an upstream rule that
stopped matching, or a config that failed to load would all report the same
reassuring nothing.

So this plants one freshly randomised, syntactically valid credential per rule
the repo depends on and requires the scanner to find every one of them. It also
plants text that merely looks credential-adjacent and requires the scanner to
stay quiet, because a rule that fires on documentation gets switched off.

Nothing here is a real secret and nothing is written into the repository: the
samples are generated from `secrets`/`uuid` into a temporary directory, so no
string in this tree has to be allowlisted to keep the scan clean.

Usage::

    python scripts/check_secret_rules.py     # needs `gitleaks` on PATH
"""

from __future__ import annotations

import json
import secrets
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CONFIG = REPO / ".gitleaks.toml"


def samples() -> dict[str, str]:
    """One synthetic credential per rule, keyed by the rule id that must fire.

    Regenerated on every run rather than fixed, so a rule cannot pass by having
    been written around one hard-coded string.
    """
    def guid() -> str:
        return str(uuid.uuid4())

    # `ntn_` + 11 digits + 35 alphanumerics, which is the shape of the token the
    # engine reads from NOTION_API_TOKEN. Covered by a gitleaks default rule, so
    # this doubles as a check that `useDefault` is actually in effect.
    notion = "ntn_" + "".join(secrets.choice("0123456789") for _ in range(11))
    notion += "".join(
        secrets.choice("abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ0123456789")
        for _ in range(35)
    )

    return {
        "notion-api-token": f"NOTION_API_TOKEN={notion}\n",
        "teams-incoming-webhook": (
            # Hyphenated tenant and an upper-case GUID on purpose: both are
            # legal, and both are what the default rule misses.
            f"https://contoso-corp.webhook.office.com/webhookb2/{guid().upper()}"
            f"@{guid()}/IncomingWebhook/{secrets.token_hex(16)}/{guid()}\n"
        ),
        "azure-logic-app-callback": (
            f"https://prod-12.westus.logic.azure.com:443/workflows/{secrets.token_hex(16)}"
            "/triggers/manual/paths/invoke?api-version=2016-06-01"
            f"&sp=%2Ftriggers%2Fmanual%2Frun&sig={secrets.token_urlsafe(32)}\n"
        ),
    }


BENIGN = (
    "See https://learn.microsoft.com/en-us/microsoftteams/ for the webhook docs.\n"
    "webhook_url = os.environ['TEAMS_WEBHOOK']\n"
    "notion_token = os.environ['NOTION_API_TOKEN']  # never inline the value\n"
    "https://outlook.office.com/mail/inbox\n"
)


def scan(directory: Path, executable: str) -> list[dict[str, object]]:
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "report.json"
        # Every argument below is a literal or a path this process just
        # created; nothing comes from the tree being scanned.
        subprocess.run(  # noqa: S603
            [
                executable,
                "dir",
                str(directory),
                "--config",
                str(CONFIG),
                "--no-banner",
                "--redact",
                "--report-format",
                "json",
                "--report-path",
                str(report),
            ],
            check=False,  # exit 1 just means "found something", which is the point
            capture_output=True,
        )
        if not report.exists():
            return []
        text = report.read_text(encoding="utf-8").strip()
        return json.loads(text) if text else []


def main() -> int:
    executable = shutil.which("gitleaks")
    if executable is None:
        print(
            "gitleaks is not on PATH. Install it from "
            "https://github.com/gitleaks/gitleaks/releases and re-run.",
            file=sys.stderr,
        )
        return 2
    if not CONFIG.exists():
        print(f"{CONFIG} not found", file=sys.stderr)
        return 2

    expected = samples()
    with tempfile.TemporaryDirectory() as tmp:
        planted = Path(tmp)
        for rule_id, content in expected.items():
            (planted / f"{rule_id}.txt").write_text(content, encoding="utf-8")
        (planted / "benign.txt").write_text(BENIGN, encoding="utf-8")
        findings = scan(planted, executable)

    fired = {str(finding["RuleID"]) for finding in findings}
    silent = sorted(set(expected) - fired)
    false_positives = sorted(
        f"{finding['RuleID']} in {Path(str(finding['File'])).name}"
        for finding in findings
        if Path(str(finding["File"])).name == "benign.txt"
    )

    for rule_id in expected:
        print(f"{'detected' if rule_id in fired else 'MISSED  '}  {rule_id}")

    if silent:
        print(
            "\nThese rules did not fire on a credential they are supposed to catch:\n  "
            + "\n  ".join(silent)
            + "\n\nA clean scan of this repository proves nothing while that is true."
            "\nCheck .gitleaks.toml for a broken regex, and check that `useDefault`"
            "\nstill pulls in the upstream rule set.",
            file=sys.stderr,
        )
    if false_positives:
        print(
            "\nThese rules fired on text that is not a credential:\n  "
            + "\n  ".join(false_positives)
            + "\n\nA rule that flags documentation is a rule people turn off.",
            file=sys.stderr,
        )

    if silent or false_positives:
        return 1
    print(f"\nall {len(expected)} rules fired; no false positives")
    return 0


if __name__ == "__main__":
    sys.exit(main())
