# Environment Rules

> This document specifies the full contract of the `ConflictEnv` OpenEnv environment.
> Any change to these rules must be reflected in `HISTORY.md`.

---

## Overview

`ConflictEnv` is a sandboxed, deterministic, episodic environment for the task of Git conflict resolution.

It follows the **OpenEnv API standard**, exposing three core methods: `reset()`, `step()`, and `state()`.

All interactions are file-based: the agent reads file content from the state and writes resolved content via actions.

---

## API Contract

### `reset() → dict`

**Purpose:** Initialize a new episode. Copies the selected task's repository into a fresh temp sandbox and returns the initial state.

**Signature:**
```python
def reset(self) -> dict:
```

**Behavior:**
1. Cleans up any existing sandbox from a previous episode
2. Copies the task directory to a fresh temp location (e.g. `tmp/sandbox_<uuid>/`)
3. Scans all Python files for conflict markers
4. Sets internal step counter to 0
5. Returns the full state dict

**Returns:**
```python
{
  "files": {
    "calculator.py": "<full file content with conflict markers>"
  },
  "conflict_count": 2,        # Total number of conflict blocks across all files
  "syntax_valid": False,      # False while markers are present
  "tests_passing": False,     # False until all conflicts resolved
  "done": False,
  "step": 0,
  "task": "easy_conflict"
}
```

**Guarantees:**
- `reset()` is always safe to call — even mid-episode
- Two consecutive `reset()` calls return identical initial states
- The sandbox is fully isolated from the original task repo

---

### `step(action) → (next_state, reward, done, info)`

**Purpose:** Accept a resolution action from the agent, apply it to the sandbox, compute reward, and return the updated state.

**Signature:**
```python
def step(self, action: dict) -> tuple[dict, float, bool, dict]:
```

**Action schema:**
```python
{
  "file": "calculator.py",           # Which file to update
  "resolution": "<full corrected file content as string>"
}
```

**Behavior (in order):**
1. Validate action schema — raise `ValueError` if `file` or `resolution` missing
2. Check `action["file"]` exists in sandbox — raise `FileNotFoundError` if not
3. Write `action["resolution"]` to sandbox file
4. Snapshot new state (re-scan conflicts, syntax, test status)
5. Compute reward via `reward_engine.compute_reward(state_before, state_after, action)`
6. Increment internal step counter
7. Check done condition: `conflict_count == 0 AND syntax_valid AND tests_passing`
8. Also set `done = True` if `step >= MAX_STEPS` (episode length cap)
9. Return `(next_state, reward, done, info)`

**Returns:**
- `next_state`: same schema as `reset()` return value
- `reward`: float in range `[−1.0, +1.0]`
- `done`: bool
- `info`: dict with debug data:
  ```python
  {
    "reward_breakdown": {
      "marker_removal": 0.30,
      "syntax": 0.20,
      "tests": 0.30,
      "semantic_penalty": 0.0
    },
    "step": 3,
    "max_steps": 10,
    "conflict_blocks_resolved_this_step": 2
  }
  ```

**Episode termination conditions:**

| Condition | `done` | Reason |
|---|---|---|
| All conflicts resolved AND syntax valid AND tests pass | `True` | **Success** |
| `step >= MAX_STEPS` (default: 10) | `True` | **Timeout** |
| Agent explicitly sends `{"file": null, "resolution": null}` | `True` | **Agent surrender** |

**Constraints:**
- Agent may only modify files that exist in the task repo
- Agent may NOT modify test files (`test_*.py` or `*_test.py`)
- Attempting to write a test file raises `PermissionError`

---

### `state() → dict`

**Purpose:** Return the current environment state without modifying anything. Safe to call at any time during an episode.

**Signature:**
```python
def state(self) -> dict:
```

**Returns:** Same schema as `reset()` return value, reflecting the current sandbox state.

**Notes:**
- Does NOT advance the step counter
- Does NOT trigger reward computation
- Safe to call multiple times in a row (idempotent)

---

## State Schema Reference

| Field | Type | Description |
|---|---|---|
| `files` | `dict[str, str]` | Filename → current file content (full text) |
| `conflict_count` | `int` | Total number of `<<<<<<<` markers across all files |
| `syntax_valid` | `bool` | `True` if all files pass `ast.parse()` |
| `tests_passing` | `bool` | `True` if all unit tests pass |
| `done` | `bool` | `True` if episode has terminated |
| `step` | `int` | Current step number (0-indexed) |
| `task` | `str` | Task name (e.g. `"easy_conflict"`) |

---

## Environment Constants

| Constant | Default | Description |
|---|---|---|
| `MAX_STEPS` | `10` | Maximum steps before forced episode termination |
| `SANDBOX_ROOT` | `"tmp/"` | Root directory for sandbox copies |
| `PROTECTED_FILES` | `["test_*.py", "*_test.py"]` | Files the agent cannot modify |
| `SUPPORTED_LANGUAGES` | `["python"]` | File types for syntax validation |

---

## Determinism Guarantee

The environment is **deterministic** given the same task and same sequence of actions:
- Same `reset()` → same initial state
- Same `action` sequence → same state/reward trajectory

This is ensured by:
- Using `uuid4()` for sandbox directory names (no collision risk)
- `gitpython` is not used for file I/O — only `shutil` and `pathlib`
- No randomness in reward computation

---

## Error Handling

| Error | Cause | Environment Response |
|---|---|---|
| `ValueError` | Missing `file` or `resolution` key in action | Raised — agent must catch |
| `FileNotFoundError` | `action["file"]` not in task repo | Raised — agent must catch |
| `PermissionError` | Agent tries to write a test file | Raised — agent must catch |
| `SandboxError` | Temp directory creation fails | Raised — environment is broken, must restart |

---

## Example Episode

```python
from env.conflict_env import ConflictEnv

env = ConflictEnv(task="easy_conflict")

# Start episode
state = env.reset()
print(state["conflict_count"])  # → 2
print(state["syntax_valid"])    # → False

# Agent resolves the file
action = {
    "file": "calculator.py",
    "resolution": "def add(a, b):\n    return a + b\n"
}
next_state, reward, done, info = env.step(action)

print(reward)                        # → 0.65 (marker + syntax + no tests yet)
print(next_state["conflict_count"])  # → 0
print(done)                          # → True if tests also pass
print(info["reward_breakdown"])
# → {"marker_removal": 0.15, "syntax": 0.20, "tests": 0.30, "semantic_penalty": 0.0}
```