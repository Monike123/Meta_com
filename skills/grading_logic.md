# Grading Logic

> This document defines the complete reward function used to evaluate the agent's conflict resolution actions.
> All values here are the authoritative source of truth — if `reward_engine.py` disagrees with this file, this file wins.
> Any change to reward values must be reflected in `HISTORY.md`.

---

## Design Philosophy

The reward function must satisfy three requirements:

1. **Dense** — Signal at every step, not just on success. Partial progress is rewarded.
2. **Calibrated** — Each component's weight reflects its difficulty and importance.
3. **Penalizing** — Bad actions (broken syntax, duplicated logic) must reduce reward to discourage shortcuts.

The agent should never be able to "game" the reward by, for example:
- Deleting all code to remove conflict markers (syntax breaks → penalty)
- Always choosing HEAD (tests fail → no test reward)
- Duplicating both branches (semantic penalty triggered)

---

## Reward Components

### 1. Conflict Marker Removal — `+0.15` per block

**Condition:** One full conflict block (`<<<...===...>>>`) is correctly removed from a file.

**Detail:**
- Reward is awarded **per block**, not per file
- The block must be **fully** removed — no partial markers remaining
- Removing a marker by deleting the entire function body does NOT award this reward (syntax check fails next)
- Counted by comparing `state_before["conflict_count"]` to `state_after["conflict_count"]`

```python
def marker_removal_reward(state_before: dict, state_after: dict) -> float:
    blocks_resolved = state_before["conflict_count"] - state_after["conflict_count"]
    return max(0.0, blocks_resolved * 0.15)
```

**Example:**
- Before: 3 blocks → After: 1 block → `blocks_resolved = 2` → reward = `+0.30`
- Before: 1 block → After: 1 block → `blocks_resolved = 0` → reward = `0.0`

---

### 2. Syntax Reward — `+0.20` or `−0.10`

**Condition (positive):** All files in the sandbox pass `ast.parse()` after this step.
**Condition (negative):** Any file fails `ast.parse()` after this step.

**Detail:**
- Evaluated across all files in the task, not just the file the agent modified
- If the agent's edit to file A breaks syntax in file A but file B was already valid → the step receives `−0.10`
- If conflict markers are still present in any file, that file automatically returns `False` for syntax (markers are not valid Python)
- Only one of `+0.20` or `−0.10` is awarded per step (not both)

```python
def syntax_reward(state_after: dict) -> float:
    if state_after["syntax_valid"]:
        return +0.20
    else:
        return -0.10
```

**Why `−0.10` not `−0.20`?**
The agent should be allowed to make a small mistake and recover. A penalty equal to the reward would make the agent overly conservative.

---

### 3. Test Reward — `+0.30`

**Condition:** All unit tests defined in the task pass after this step.

**Detail:**
- Binary — you get `+0.30` if ALL tests pass, `0.0` otherwise
- Partial test passing (e.g. 3/5 passing) does NOT give partial reward in v1
- Stretch goal for v2: `+0.06 × tests_passed` for partial credit
- Tests are run via `pytest` in a subprocess on the sandbox directory
- Test reward is only possible once `syntax_valid == True` (pytest can't collect if syntax is broken)

```python
def test_reward(state_after: dict) -> float:
    if state_after["tests_passing"]:
        return +0.30
    return 0.0
```

**Why is test reward the highest single component?**
Passing tests is the definitive proof that the conflict was resolved correctly. Marker removal and syntax validity are necessary conditions but not sufficient — tests confirm semantic correctness.

---

### 4. Semantic Duplication Penalty — `−0.20`

**Condition:** The agent's resolution duplicates a logic block that was already present in one of the branches.

**Detail:**
- Detected by comparing AST node sets of the resolved file after the step
- If the same function body (or statement sequence) appears more than once, the penalty is triggered
- Uses tree-level comparison, not string comparison, to catch reformatted duplicates
- Only triggered once per step regardless of how many duplicates exist

```python
def semantic_penalty(state_after: dict, action: dict) -> float:
    resolved_content = action["resolution"]
    if detect_ast_duplication(resolved_content):
        return -0.20
    return 0.0
```

**Why penalize duplication?**
The "take both" naive strategy (paste HEAD block + incoming block without merging) would pass marker removal and potentially syntax checks, but produces lower-quality code. This penalty teaches the agent to produce clean merges.

**v1 Note:** Semantic duplication detection is a stretch goal. In v1, this component returns `0.0` always and is a no-op until implemented.

---

## Aggregated Reward Function

All components are summed into a single scalar reward returned by `step()`.

```python
def compute_reward(
    state_before: dict,
    state_after: dict,
    action: dict
) -> float:
    reward = 0.0
    reward += marker_removal_reward(state_before, state_after)
    reward += syntax_reward(state_after)
    reward += test_reward(state_after)
    reward += semantic_penalty(state_after, action)

    # Clamp to valid range
    return max(-1.0, min(1.0, reward))
```

**Clamp range:** `[−1.0, +1.0]`

This ensures reward is always a bounded scalar, compatible with standard RL training loops.

---

## Reward Table Summary

| Component | Trigger | Value | Max per Episode |
|---|---|---|---|
| Marker removal | Per conflict block fully resolved | `+0.15` | `+0.45` (3 blocks) |
| Syntax valid | All files parse after step | `+0.20` | `+0.20` |
| Syntax invalid | Any file fails parse after step | `−0.10` | N/A |
| Tests pass | All unit tests pass | `+0.30` | `+0.30` |
| Semantic dupe | Duplicated logic detected in resolution | `−0.20` | N/A |

**Maximum positive reward per episode:** `0.45 + 0.20 + 0.30 = 0.95`
**Minimum possible reward per step:** `−0.30` (syntax penalty + semantic penalty)

---

## Success Condition

An episode is considered a **success** when all three conditions are simultaneously true at any step:

| Condition | Check |
|---|---|
| All conflict markers removed | `state["conflict_count"] == 0` |
| All files syntactically valid | `state["syntax_valid"] == True` |
| All unit tests passing | `state["tests_passing"] == True` |

When `done == True` and all three conditions hold → **success**.
When `done == True` due to step cap (`step >= MAX_STEPS`) → **timeout / failure**.

---

## Episode Reward Examples

### Example A — Perfect Resolution (Easy Task, 2 blocks)

| Step | Action | Marker Δ | Syntax | Tests | Semantic | Step Reward | Cumulative |
|---|---|---|---|---|---|---|---|
| 1 | Resolves both conflict blocks | −2 | ✅ | ✅ | Clean | `0.30 + 0.20 + 0.30 = 0.80` | `0.80` |

Episode ends on step 1 (done = True). Total reward = `0.80`.

---

### Example B — Multi-Step Resolution (Medium Task, 3 blocks)

| Step | Action | Marker Δ | Syntax | Tests | Semantic | Step Reward | Cumulative |
|---|---|---|---|---|---|---|---|
| 1 | Resolves utils.py (2 blocks) | −2 | ✅ | ❌ | Clean | `0.30 + 0.20 = 0.50` | `0.50` |
| 2 | Updates main.py call site (0 blocks, fixes tests) | 0 | ✅ | ✅ | Clean | `0.20 + 0.30 = 0.50` | `1.00` → clamped → `0.95` |

Episode ends on step 2 (done = True). Total reward = `0.95`.

---

### Example C — Bad Resolution (Syntax Error Introduced)

| Step | Action | Marker Δ | Syntax | Tests | Semantic | Step Reward | Cumulative |
|---|---|---|---|---|---|---|---|
| 1 | Attempts resolution but introduces indent error | −1 | ❌ | ❌ | Clean | `0.15 − 0.10 = 0.05` | `0.05` |
| 2 | Fixes syntax | 0 | ✅ | ❌ | Clean | `+0.20` | `0.25` |
| 3 | Resolves remaining block, tests pass | −1 | ✅ | ✅ | Clean | `0.15 + 0.20 + 0.30 = 0.65` | `0.90` |

Episode ends step 3. Total = `0.90`.

---

## Reward Engineering Notes

- **Do not** change reward values mid-experiment without logging in `HISTORY.md` — reward changes invalidate prior training runs
- **Do** run the reward calibration script (`tests/test_reward_calibration.py`) after any value change
- **Consider** normalizing total episode reward by number of steps for fair comparison between tasks of different lengths
- **Future:** Reward shaping (adding potential-based bonuses) may be needed for RL training stability on the hard task