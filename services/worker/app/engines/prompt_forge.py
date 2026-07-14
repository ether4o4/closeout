"""Prompt Forge — turn a dossier/task into an execution-ready coding prompt.

Produces complete, constraint-bearing prompts (not generic summaries) tailored
to a target agent: Codex, Claude Code, GitHub Copilot, a generic terminal agent,
or a UI prototyping tool.
"""
from __future__ import annotations

TARGETS = {
    "claude_code": "Claude Code",
    "codex": "Codex",
    "copilot": "GitHub Copilot coding agent",
    "terminal": "General terminal coding agent",
    "ui": "UI prototyping tool",
}


def build_prompt(ctx: dict, target: str = "claude_code") -> str:
    """ctx keys: repo_name, branch, verified_state (list[str]), objective,
    constraints (list[str]), files (list[str]), decisions (list[str]),
    tests (list[str]), acceptance (list[str]), forbidden (list[str])."""
    target_label = TARGETS.get(target, "coding agent")
    repo = ctx.get("repo_name", "the repository")
    branch = ctx.get("branch", "a new working branch")

    def bullets(items, empty="(none recorded)"):
        items = [i for i in (items or []) if i]
        return "\n".join(f"- {i}" for i in items) if items else f"- {empty}"

    forbidden = ctx.get("forbidden") or [
        "Do not fabricate results, mock data, or placeholder handlers.",
        "Do not mark work complete unless it is verified by running it.",
        "Do not remove or contradict the preserved decisions below.",
        "Do not force-push or push directly to a protected branch.",
    ]
    tests = ctx.get("tests") or ["Run the project's existing test suite and report pass/fail counts."]
    acceptance = ctx.get("acceptance") or [
        "The stated objective is achieved and demonstrated by running the code.",
        "No regressions in existing passing tests.",
        "Changes are minimal, reviewed, and confined to the listed files where possible.",
    ]

    ui_extra = ""
    if target == "ui":
        ui_extra = (
            "\n## Design constraints\n"
            "- Match the existing visual language; do not introduce a new design system.\n"
            "- Prioritize the primary user workflow over decorative surfaces.\n"
        )

    return f"""# Execution Prompt for {target_label}

## Repository context
- Repository: **{repo}**
- Working branch: `{branch}`
- Assembled by CLOSEOUT from verified programmatic evidence + confirmed decisions.

## Current verified state
{bullets(ctx.get("verified_state"), "State not yet analyzed.")}

## Objective
{ctx.get("objective", "Complete the next release-blocking task.")}

## Constraints
{bullets(ctx.get("constraints"))}

## Files likely involved
{bullets(ctx.get("files"), "To be discovered during analysis.")}

## Decisions that MUST be preserved
{bullets(ctx.get("decisions"), "No confirmed decisions on record — do not invent architecture; ask if unclear.")}

## Tests to run
{bullets(tests)}

## Acceptance criteria
{bullets(acceptance)}

## Forbidden shortcuts
{bullets(forbidden)}
{ui_extra}
## Required final report
Return: (1) a summary of what changed and why, (2) the exact commands you ran and
their output, (3) test results with pass/fail counts, (4) any acceptance criteria
NOT met and why, and (5) a unified diff of all changes. Do not claim success for
anything you did not actually run and observe.
"""
