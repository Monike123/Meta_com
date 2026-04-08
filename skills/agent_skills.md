# Agent Skills

> This document specifies the 5 core skill modules that the Git Conflict Resolver agent uses.
> Each skill is a distinct, testable Python module in `agent/`.
> Skills are called in sequence during an episode.

---

## Skill Overview

| # | Skill Name | Module | Input | Output |
|---|---|---|---|---|
| 1 | Conflict Detection | `conflict_detector.py` | File content string | List of `ConflictBlock` objects |
| 2 | Syntax Validation | `validator.py` | File content string | `(bool, str)` — valid + error msg |
| 3 | Cross-file Dependency Resolution | `dependency_resolver.py` | All files + changed function name | List of `CallSite` objects |
| 4 | Semantic Merge Resolution | `resolver.py` | `ConflictBlock` + context | Resolved string (merged content) |
| 5 | Test Validation | `test_runner.py` | Task directory path | `TestResult` object |

---

## Skill 1 — Conflict Detection (`agent/conflict_detector.py`)

### Purpose

Scan a file's content for Git conflict markers and extract structured conflict blocks.

### Conflict Marker Pattern

Git inserts 3 types of markers during a failed merge:

```
<<<<<<< HEAD
<lines from current branch (HEAD)>
=======
<lines from incoming branch>
>>>>>>> branch-name
```

The agent must identify every such triplet in a file.

### Data Structure

```python
@dataclass
class ConflictBlock:
    head_lines: list[str]      # Lines from HEAD (before =======)
    incoming_lines: list[str]  # Lines from incoming branch (after =======)
    start_line: int            # Line number of <<<<<<< marker
    end_line: int              # Line number of >>>>>>> marker
    raw_block: str             # Full original block text (for replacement)
```

### Function Signature

```python
def detect_conflicts(file_content: str) -> list[ConflictBlock]:
    """
    Parse file_content and return all conflict blocks found.
    Returns empty list if no conflicts exist.
    """
```

### Algorithm

```
1. Split content into lines
2. Scan line by line:
   - If line starts with "<<<<<<<": open a new block, record start_line
   - While inside block and line doesn't start with "=======": append to head_lines
   - When "=======" found: switch to collecting incoming_lines
   - When ">>>>>>>" found: close block, record end_line, append to result
3. Return list of ConflictBlock
```

### Edge Cases

| Case | Handling |
|---|---|
| No conflicts | Return `[]` |
| Empty file | Return `[]` |
| Nested conflict markers (rare) | Log warning, attempt best-effort parse |
| Missing `>>>>>>>` (malformed) | Raise `MalformedConflictError` |
| Multiple blocks in one file | All blocks collected and returned |

### Unit Tests (`tests/test_conflict_detector.py`)

- ✅ Single block detected correctly
- ✅ Two blocks in same file both detected
- ✅ File with no markers returns `[]`
- ✅ Empty file returns `[]`
- ✅ HEAD and incoming lines extracted correctly
- ✅ `start_line` and `end_line` are accurate

---

## Skill 2 — Syntax Validation (`agent/validator.py`)

### Purpose

After the agent applies a resolution, validate that the resulting file is syntactically correct Python. Prevents the agent from introducing broken code.

### Function Signature

```python
def validate_syntax(file_content: str) -> tuple[bool, str]:
    """
    Returns (True, "") if file parses cleanly.
    Returns (False, error_message) if SyntaxError is raised.
    """
```

### Implementation

```python
import ast

def validate_syntax(file_content: str) -> tuple[bool, str]:
    if has_conflict_markers(file_content):
        return False, "File still contains conflict markers — cannot parse"
    try:
        ast.parse(file_content)
        return True, ""
    except SyntaxError as e:
        return False, f"SyntaxError at line {e.lineno}: {e.msg}"
    except IndentationError as e:
        return False, f"IndentationError at line {e.lineno}: {e.msg}"
```

### Notes

- Must check for conflict markers **before** calling `ast.parse()` — markers cause misleading `SyntaxError`
- Works on Python files only (v1 scope)
- For multi-file tasks, validate all files and aggregate results

### Unit Tests (`tests/test_validator.py`)

- ✅ Valid Python file returns `(True, "")`
- ✅ File with `SyntaxError` returns `(False, <message>)`
- ✅ File with `IndentationError` returns `(False, <message>)`
- ✅ File with conflict markers returns `(False, "File still contains conflict markers...")`
- ✅ Empty file returns `(True, "")` — empty is valid Python

---

## Skill 3 — Cross-file Dependency Resolution (`agent/dependency_resolver.py`)

### Purpose

When a function's signature changes in one file (due to conflict resolution), automatically find all call sites in other files that use the old signature. This enables the agent to fix multi-file tasks.

### Data Structure

```python
@dataclass
class CallSite:
    file: str        # Which file contains the call
    line: int        # Line number of the call
    original: str    # Original call string (for replacement)
```

### Function Signature

```python
def find_call_sites(
    files: dict[str, str],
    changed_function: str,
    old_signature: str,
    new_signature: str
) -> list[CallSite]:
    """
    Scans all files for calls to changed_function using old_signature.
    Returns list of CallSite objects indicating where updates are needed.
    """
```

### Algorithm

```
1. For each file in files.values():
   2. Scan each line for occurrences of changed_function name
   3. If found, check if the call matches old_signature pattern
   4. If match: record file name, line number, original call string
5. Return all call sites
```

### Use Case Example

```python
# utils.py AFTER resolution — new signature:
def calculate(a, b, mode="add"):  # new `mode` param added

# main.py — still using old signature:
result = calculate(5, 3)  # ← CallSite found here (missing `mode`)
```

The agent uses `find_call_sites()` to discover `main.py:3` and update it to `calculate(5, 3, mode="add")`.

### Unit Tests (`tests/test_dependency_resolver.py`)

- ✅ Single call site in one file detected
- ✅ Multiple call sites across multiple files all detected
- ✅ Files with no calls return `[]`
- ✅ Does not flag calls to similarly-named functions incorrectly

---

## Skill 4 — Semantic Merge Resolution (`agent/resolver.py`)

### Purpose

Given a `ConflictBlock`, determine the correct merged content that satisfies both branches' intentions. This is the core "reasoning" skill of the agent.

### Function Signature

```python
def resolve_conflict(
    block: ConflictBlock,
    strategy: str = "auto",
    context: str = ""
) -> str:
    """
    Returns the resolved string that replaces the entire conflict block.
    strategy: "rule" | "ast" | "llm" | "auto"
    context: surrounding code (for LLM prompting)
    """
```

### Resolution Strategies (in priority order)

**Strategy 1 — Rule-Based ("rule")**

Handles simple cases deterministically:

| Case | Rule |
|---|---|
| HEAD is empty, incoming has content | Use incoming |
| Incoming is empty, HEAD has content | Use HEAD |
| HEAD and incoming are identical | Use either (same output) |
| HEAD content is a subset of incoming | Use incoming |
| Incoming content is a subset of HEAD | Use HEAD |
| Both add distinct non-overlapping lines | Concatenate (HEAD lines first, then incoming) |

```python
def resolve_rule_based(block: ConflictBlock) -> str | None:
    # Returns resolved string, or None if rule doesn't apply
```

---

**Strategy 2 — AST-Based ("ast")**

Parse both HEAD and incoming as AST trees. Compare the AST node sets:
- Nodes in HEAD only → must be in output
- Nodes in incoming only → must be in output
- Nodes in both → include once (deduplication)
- Nodes that conflict structurally → fall through to LLM

```python
def resolve_ast_merge(block: ConflictBlock) -> str | None:
    # Returns resolved string, or None if AST comparison fails
```

---

**Strategy 3 — LLM-Based ("llm")**

Construct a prompt with:
- The full conflict block
- Surrounding code context
- The task description
- Instruction: "Merge these two branches of code into one correct implementation"

Use an LLM API (OpenAI GPT-4, or local model via Ollama) to generate the resolution. Validate the result with Skill 2 before accepting.

```python
def resolve_llm(block: ConflictBlock, context: str) -> str:
    # Always returns a string (may be wrong — validated downstream)
```

---

**Strategy 4 — Auto ("auto")** ← Default

```
try rule-based → if works, return result
else try ast-based → if works, return result
else use llm → return result
```

### Unit Tests (`tests/test_resolver.py`)

- ✅ Rule-based: identical blocks resolve to single copy
- ✅ Rule-based: subset blocks resolve to superset
- ✅ Rule-based: disjoint additions both appear in output
- ✅ AST-based: merged AST is valid Python
- ✅ LLM fallback: output passes syntax validation (mocked LLM)
- ✅ Resolved output has no conflict markers

---

## Skill 5 — Test Validation (`agent/test_runner.py`)

### Purpose

Execute the task's unit tests and return a structured result. The test result is used by the reward engine to assign the `+0.30` test-pass reward component.

### Data Structure

```python
@dataclass
class TestResult:
    passed: int      # Number of tests that passed
    failed: int      # Number of tests that failed
    errors: int      # Number of tests that errored (not failed)
    total: int       # Total tests collected
    all_passed: bool # True only if failed == 0 and errors == 0
    output: str      # Full pytest stdout (for debugging)
    exit_code: int   # Subprocess return code
```

### Function Signature

```python
def run_tests(task_path: str, timeout: int = 30) -> TestResult:
    """
    Run pytest in the given task directory.
    Returns TestResult. Never raises — always returns a result.
    """
```

### Implementation

```python
import subprocess

def run_tests(task_path: str, timeout: int = 30) -> TestResult:
    try:
        result = subprocess.run(
            ["pytest", task_path, "--timeout=10", "-q", "--tb=short"],
            capture_output=True,
            text=True,
            timeout=timeout
        )
        return parse_pytest_output(result.stdout, result.returncode)
    except subprocess.TimeoutExpired:
        return TestResult(0, 0, 1, 0, False, "Timeout expired", -1)
    except Exception as e:
        return TestResult(0, 0, 1, 0, False, str(e), -1)
```

### Output Parsing

Parse pytest's compact output:
```
3 passed, 1 failed in 0.52s
```
Extract `passed`, `failed`, `errors` counts via regex.

### Unit Tests (`tests/test_test_runner.py`)

- ✅ All-passing task returns `TestResult(all_passed=True)`
- ✅ Failing task returns `TestResult(failed >= 1)`
- ✅ Timeout returns `TestResult` with error (no exception raised)
- ✅ Non-existent path returns graceful `TestResult` with error