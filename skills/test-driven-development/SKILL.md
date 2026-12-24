---
name: test-driven-development
description: Use when implementing any feature or bugfix, before writing implementation code
---

# Test-Driven Development (TDD)

Write the test first. Watch it fail. Write minimal code to pass.
**Core principle:** if you did not watch the test fail, you do not know it tests the right thing.

## When to Use

Always: new features, bug fixes, refactoring, behavior changes.

**Controlled configuration-file exception:** a declarative config/spec or Markdown-documentation change is exempt from new unit
tests only when **(a)** a human-authored issue AC requests that config/spec change **or** a PO decision is recorded in the
issue/PR, **and (b)** applicable config-harness evidence is present (Tier A `run-config-gate.sh` plus the relevant Tier B suite).
Permission-affecting or runtime configuration such as `opencode.jsonc` is behavior-changing and **never exempt**; there is no
blanket documentation exception (parity with `agents/code-reviewer.md` Gate 4).

## The Iron Law

```
NO PRODUCTION CODE WITHOUT A FAILING TEST FIRST
```

Wrote code before the test? Delete it and start over — no keeping it as "reference", no adapting it.

## Red-Green-Refactor

```mermaid
flowchart LR
    RED["RED\nfailing test"] --> VFAIL{"Fails correctly?"}
    VFAIL -->|no| RED
    VFAIL -->|yes| GREEN["GREEN\nminimal code"]
    GREEN --> VPASS{"All green?"}
    VPASS -->|no| GREEN
    VPASS -->|yes| REFACTOR["REFACTOR\nclean up"]
    REFACTOR --> VPASS
    VPASS -->|next| RED
```

- **RED:** one behavior, clear name, real code. Run the test and watch it fail for the expected
  reason (missing feature, not a typo). Passes immediately? You are testing existing behavior — fix the test.
- **GREEN:** simplest code that passes — no extra features or speculative parameters (YAGNI); a failure is fixed in the code, not the test.
- **REFACTOR:** after green only — remove duplication, improve names, extract helpers. Stay green.
- **Repeat** with the next failing test.

## Good Tests

| Quality | Good | Bad |
| :--- | :--- | :--- |
| **Minimal** | One thing. "and" in the name? Split it. | `test('validates email and domain and whitespace')` |
| **Clear** | Name describes behavior | `test('test1')` |

Tests written after code pass immediately and prove nothing: test-first forces you to see the failure, which proves the test catches the bug.

## Rust Pattern

```rust
#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rejects_empty_prompt() {
        assert_eq!(validate_prompt(""), Err("Prompt cannot be empty"));
    }
}
```

Verify RED (`cargo test rejects_empty_prompt` → 0 passed; 1 failed), write the minimal `Result`-returning function, verify GREEN.
Gate: `cargo fmt --check && cargo clippy -- -D warnings && cargo test`.

## Python Pattern

```python
import pytest
from kratos_mcp.models import PromptInput

def test_rejects_empty_prompt():
    with pytest.raises(ValueError, match="Prompt cannot be empty"):
        PromptInput(prompt="")
```

Verify RED (`pytest -W error` → FAILED), then minimal code, then GREEN. Gate: `ruff check . && black --check . &&
isort --check-only . && mypy --strict . && pytest -W error --cov=. --cov-fail-under=80` (80% enforced floor; 100% on critical paths).

## Mocking — The Three Iron Laws

```
1. NEVER test mock behavior
2. NEVER add test-only methods to production classes
3. NEVER mock without understanding dependencies
```

Test what the code does, not what the mocks do. Asserting a mock exists or was called proves nothing about real behavior; put
cleanup helpers in test utilities, never as test-only methods on production classes; before mocking, ask what side effects the
method has and whether this test depends on them — mock the slow/external boundary at the lowest level, mirroring the full real data.

## Rationalizations to Reject

| Excuse | Reality |
| :--- | :--- |
| "Too simple to test" | Simple code breaks; the test takes seconds. |
| "I'll test after" | Tests passing immediately prove nothing. |
| "TDD slows me down" | TDD is faster than debugging in production. |

## Verification Checklist

- [ ] Every new function/method has a test
- [ ] Each test watched failing for the expected reason before implementation
- [ ] Minimal code written to pass each test; all tests pass with pristine output (no warnings)
- [ ] Real code exercised (mocks only at unavoidable boundaries); edge cases and error paths covered

Can't check every box? You skipped TDD — start over.

## When Stuck

| Problem | Solution |
| :--- | :--- |
| Don't know how to test | Write the wished-for API; write the assertion first; re-read the issue AC. |
| Test too complicated | Design too complicated — simplify the interface. |

Found a bug? Write a failing test that reproduces it, follow the cycle. Never fix a bug without a test.

## Final Rule

`Production code → test exists and failed first; otherwise → not TDD.` Only the controlled configuration-file exception above exempts a change.
