# Agent Purpose

> This document defines the core mission, design constraints, and behavioral contract of the Git Conflict Resolver agent.

---

## Mission Statement

The agent's purpose is to **autonomously resolve Git merge conflicts** inside a sandboxed repository environment, producing code that is syntactically valid, semantically correct, and passes all defined unit tests.

The agent operates as a decision-making system inside the `ConflictEnv` OpenEnv environment. It receives structured observations about the repository state and produces resolution actions — one file at a time — until all conflicts are cleared and all tests pass.

---

## Primary Objective

> **Produce conflict-free, executable, test-passing code.**

No conflict markers (`<<<<<<<`, `=======`, `>>>>>>>`) may remain in any file.  
All files must pass Python AST syntax validation.  
All task-defined unit tests must pass.

Only when all three conditions are simultaneously true is the episode considered a success.

---

## What the Agent Must Do

| Capability | Description |
|---|---|
| **Detect conflict markers** | Scan file content for the 3-line conflict marker pattern and identify block boundaries |
| **Understand both branch changes** | Read the HEAD block and the incoming block and determine the intent of each |
| **Merge logic correctly** | Combine the two blocks in a way that satisfies both branches' intentions |
| **Preserve syntax correctness** | Ensure the resolved file is parseable Python (no syntax errors) |
| **Update dependent files** | If a function signature changed, find and update all call sites in other files |
| **Ensure tests pass** | Run the task's unit tests and confirm all pass post-resolution |
| **Avoid duplication** | Do not copy the same logic block twice — consolidate into a single clean implementation |

---

## What the Agent Must NOT Do

| Prohibited Behavior | Why |
|---|---|
| Delete entire functions to remove conflicts | Tests will fail — this is not a resolution |
| Always pick HEAD or always pick incoming | This is "mine" or "theirs" strategy — fails semantic tasks |
| Introduce new logic not present in either branch | Out of scope — agent should only merge, not invent |
| Leave any conflict markers in the output | Markers in output = episode failed regardless of other metrics |
| Modify test files | Test files define the success criteria — they must not be touched |

---

## Agent Input / Output Contract

### Input (from environment `state()`)

```python
{
  "files": {
    "calculator.py": "def add(a, b):\n<<<<<<< HEAD\n    return a + b\n=======\n    return a + b + 1\n>>>>>>> feature\n"
  },
  "conflict_count": 1,
  "syntax_valid": False,
  "tests_passing": False,
  "done": False
}
```

### Output (action sent to `step()`)

```python
{
  "file": "calculator.py",
  "resolution": "def add(a, b):\n    return a + b\n"
}
```

The agent selects one file, decides the resolution, and returns the **complete resolved file content** as a string. The environment then applies it, re-evaluates state, and returns the reward.

---

## Episode Lifecycle

```
env.reset()
  └─► Agent receives initial state (conflict markers present)

  Loop:
    Agent calls Skill 1 (detect conflicts in files)
    Agent calls Skill 4 (resolve one conflict block)
    Agent sends action to env.step()
    Env returns (next_state, reward, done, info)
    Agent calls Skill 2 (check syntax of resolved file)
    If done or no conflicts remain: break

env → success if conflict_count == 0 AND syntax_valid AND tests_passing
```

---

## Success Criteria Summary

| Criterion | Check |
|---|---|
| Zero conflict markers | `state["conflict_count"] == 0` |
| All files syntactically valid | `state["syntax_valid"] == True` |
| All unit tests passing | `state["tests_passing"] == True` |
| No duplicated logic | No semantic penalty triggered |
| Episode complete | `state["done"] == True` |

---

## Design Constraints

1. **Language scope:** Python only for v1. Java/JS support planned for v2.
2. **Max episode length:** 10 steps (prevents infinite loops).
3. **Action granularity:** One file per action (not one block per action).
4. **Determinism:** Rule-based resolution must produce the same output for the same input every time.
5. **No file creation:** Agent can only modify existing files, not create new ones.
6. **No test modification:** Test files are read-only from the agent's perspective.