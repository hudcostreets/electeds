"""Run a Claude agent in this repo with the Claude Agent SDK, for the roster workflow's `update` and `review` jobs.

In GitHub Actions it signs in to Claude by workload identity federation: the job's `ANTHROPIC_FEDERATION_RULE_ID`,
`ANTHROPIC_ORGANIZATION_ID` and `ANTHROPIC_SERVICE_ACCOUNT_ID` name a Claude Console federation rule, and a
background thread keeps a fresh GitHub OIDC token in `ANTHROPIC_IDENTITY_TOKEN_FILE`, which Claude exchanges for
10-minute tokens. GitHub's tokens last about 5 minutes and each can be exchanged only once. Elsewhere, it uses
whatever credentials Claude Code would.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from threading import Event, Thread
from typing import Any
from urllib.parse import quote
from urllib.request import Request, urlopen

err = partial(print, file=sys.stderr)

AUDIENCE = "https://api.anthropic.com"
REFRESH_SECONDS = 4 * 60


class AgentError(Exception):
    pass


@dataclass
class Result:
    text: str | None
    structured: Any
    cost_usd: float | None


class GitHubIdentity:
    """Keeps a fresh GitHub OIDC token, for Claude to exchange, in a file only this user can read.

    Takes the runner's token-request credentials out of the environment, so the agent's commands can't mint tokens.
    """

    def __init__(self, path: Path):
        self.path = path
        self.url = os.environ.pop("ACTIONS_ID_TOKEN_REQUEST_URL")
        self.bearer = os.environ.pop("ACTIONS_ID_TOKEN_REQUEST_TOKEN")
        self.stop = Event()

    def fetch(self) -> str:
        request = Request(f"{self.url}&audience={quote(AUDIENCE, safe='')}", headers={"Authorization": f"Bearer {self.bearer}"})
        with urlopen(request, timeout=30) as response:
            return json.load(response)["value"]

    def write(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(self.fetch())
        tmp.chmod(0o600)
        tmp.replace(self.path)

    def refresh(self) -> None:
        while not self.stop.wait(REFRESH_SECONDS):
            try:
                self.write()
            except (OSError, KeyError, ValueError) as e:  # the current token stays, and the next round tries again
                err(f"Couldn't refresh the GitHub identity token: {e}")

    def __enter__(self) -> GitHubIdentity:
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.write()
        os.environ["ANTHROPIC_IDENTITY_TOKEN_FILE"] = str(self.path)
        Thread(target=self.refresh, daemon=True).start()
        return self

    def __exit__(self, *_) -> None:
        self.stop.set()
        self.path.unlink(missing_ok=True)


def federated() -> bool:
    """Whether this is a GitHub Actions job set up to sign in to Claude by federation."""
    return bool(os.environ.get("ANTHROPIC_FEDERATION_RULE_ID")) and "ACTIONS_ID_TOKEN_REQUEST_URL" in os.environ


def _log(message) -> None:
    from claude_agent_sdk import AssistantMessage, TextBlock, ToolUseBlock

    if not isinstance(message, AssistantMessage):
        return
    for block in message.content:
        if isinstance(block, TextBlock) and block.text.strip():
            err(block.text.strip())
        elif isinstance(block, ToolUseBlock):
            arg = next((str(v) for v in block.input.values() if isinstance(v, str)), "")
            err(f"→ {block.name}({arg[:200]})")


async def _run(prompt: str, options) -> Result:
    from claude_agent_sdk import ResultMessage, query

    result = None
    async for message in query(prompt=prompt, options=options):
        _log(message)
        if isinstance(message, ResultMessage):
            result = message
    if result is None:
        raise AgentError("The agent ended without a result")
    err(f"{result.subtype}: {result.num_turns} turns, ${result.total_cost_usd or 0:.2f}")
    if result.is_error or (options.output_format and result.structured_output is None):
        detail = "; ".join(result.errors or []) or result.result or ""
        status = f" (HTTP {result.api_error_status})" if result.api_error_status else ""
        raise AgentError(f"The agent failed{status}: {result.subtype}: {detail}")
    return Result(text=result.result, structured=result.structured_output, cost_usd=result.total_cost_usd)


def run(
    prompt: str,
    *,
    allow: list[str],
    budget_usd: float,
    effort: str,
    model: str,
    schema: dict | None,
    tools: list[str],
) -> Result:
    """Run `prompt` in the current directory, with only `tools`, and `allow`'s permission rules. Anything else the
    agent tries is refused, not asked about."""
    from anyio import run as arun
    from claude_agent_sdk import ClaudeAgentOptions

    identity_dir = Path(os.environ.get("RUNNER_TEMP") or Path.cwd() / "tmp") / "claude-identity"
    options = ClaudeAgentOptions(
        model=model,
        effort=effort,
        max_budget_usd=budget_usd,
        permission_mode="dontAsk",
        tools=tools,
        allowed_tools=allow,
        disallowed_tools=[f"Read(/{identity_dir}/**)"],
        system_prompt={"type": "preset", "preset": "claude_code"},
        setting_sources=["project"],
        output_format={"type": "json_schema", "schema": schema} if schema else None,
    )
    if not federated():
        return arun(_run, prompt, options)
    with GitHubIdentity(identity_dir / "token"):
        return arun(_run, prompt, options)
