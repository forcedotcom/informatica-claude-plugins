# Catalog inputs — ask one by one

After CDGC measures 1–11 are counted (so `T_proc` is known), ask these inputs **one question per turn**. Wait for the answer before the next question. Never put two of them in the same message or the same AskQuestion form.

Use AskQuestion when it is available (one question, `allow_multiple: false`). Otherwise paste the prompt below and wait. The built-in **Other** answer is how the user types a number that is not one of the listed choices.

The quoted prompts are what the user sees. Do **not** put `A`, `D`, `U`, `A_proc`, `T_proc`, `EVAL`, `W`, `P`, or `C_up` in the question. Store the answer under the same symbol as before. The details log, formulas, and measure math are unchanged.

| Stored as | What the number means | Report confirmation label |
|---|---|---|
| `A` | Catalog sources that still need a scan, beyond this assessment | Additional catalog sources |
| `D` | Days in which a last scan still counts as fresh | Freshness window |
| `U` | Unstructured files known to the user and not yet in the catalog | Unstructured assets |
| `A_proc` | Business processes missing from the catalog | Processes not yet documented |
| `EVAL` | Percentage of the AI use case covered by evaluations | Eval coverage |
| `W` | Days of completed Cloud Data Integration jobs used for pipeline uptime | Pipeline uptime window |
| `P` | User-supplied completion percentage when that window has no completed job | Pipeline completion |

Do **not** ask for `A_class`. Use-case letter **A** is not catalog input `A`. Catalog `A` is not `A_proc`. Freshness `D` is not pipeline `W`. `W` is not `P`. Say that only in agent instructions, never in the question.

Skip `A_proc` only when `T_proc = 0`. Do not tell the user that symbol. Do not skip `A`, `D`, `U`, `EVAL`, or `W`. Do not query Job Management until `W` is set. Ask `P` only after Monitor when `C_up = 0`. Do not ask `P` when Job Management auth failed after retry.

## 1. A

Prompt, exact:

```text
How many catalog sources still need a scan, beyond the sources already in this assessment? Choose None if there are no more.
```

Choices: `None`, then `Type a count`. Do not offer 1, 5, or 10. No default. `None` and `0` store `0`. A typed non-negative integer stores that integer. `Type a count` is not a value — ask again for the number only. Re-ask this question only until the stored value is a non-negative integer.

## 2. D

Prompt, exact:

```text
How many days should a source count as freshly scanned? The last scan must fall inside this window. 15 days is the usual choice.
```

Choices, in order: `15 days` (Recommended), `7 days`, `30 days`. Other = a custom positive number of days. If the user picks 15, says “default”, or omits a number after this question was shown, `D = 15`.

## 3. U

Prompt, exact:

```text
How many unstructured files do you know about that are not in the catalog yet? Choose None if there are none.
```

Choices: `None`, then `Type a count`. No default. Same storing rules as additional catalog sources. Re-ask this question only until the stored value is a non-negative integer.

## 4. A_proc

Ask only when `T_proc > 0`. Substitute the live count. Prompt:

```text
How many business processes are still missing from the catalog? It already lists <published process count> published processes. Choose None if every process is already listed. Count processes only, not catalog sources.
```

Example when the catalog has 426 published processes: “It already lists 426 published processes.” Substitute that live count. Never leave the placeholder, never say `T_proc` or `A_proc`, and never reuse the additional-catalog-source count.

Choices: `None`, then `Type a count`. No default. Same storing rules as additional catalog sources. Re-ask this question only until the stored value is a non-negative integer.

When the catalog has no published processes (`T_proc = 0`), do not ask and do not announce the skip. Process coverage is **0%** and store `A_proc = 0`.

## 5. EVAL

Ask for **every** use-case letter (A–E), after `A_proc` (or after `U` when `A_proc` is skipped) and before `W`. This is the Eval coverage measure (Provable/Trust, paired with lineage coverage).

Prompt, exact:

```text
How much of this AI use case is covered by evaluations (eval test sets, golden answers, or automated eval runs)? Enter a percentage from 0 to 100.
```

Choices: none required. Accept a number from **0** through **100** (optional trailing `%`), at most two decimal places. Strip `%` and whitespace. Examples: `60`, `60%`, `0`, `100`.

- If the reply is missing, not a number, below 0, or above 100, re-ask only this question. **No default.**
- Set `EVAL` to that number. Eval coverage = `EVAL`. Label the score **user-supplied** (`valueLabel: Customer-attested` in the report JSON).
- `0` is a valid answer and makes Eval coverage **0%**.

## 6. W

Prompt, exact:

```text
Over how many recent days should pipeline uptime be measured? Count completed Cloud Data Integration jobs in that window. 2 days is the usual choice.
```

Choices, in order: `2 days` (Recommended), `7 days`, `15 days`, `30 days`. Other = a custom positive number of days. If the user picks 2, says “default”, or the reply is omitted, not a number, or not positive, `W = 2`.

Only after `W` is set, run pipeline uptime via Job Management.

## 7. P (only when `C_up = 0`)

Ask **after** Monitor, only when the Job Management calls succeeded and no completed Cloud Data Integration job is in the window (`C_up = 0`). Do not divide. Do not report 0% as an observed ratio.

Prompt, exact:

```text
No Cloud Data Integration job completed in that window. What percentage of jobs should count as successfully completed? Use a number from 0 to 100.
```

Choices: none required. Accept a number from **0** through **100** (optional trailing `%`). Strip `%` and whitespace. Examples: `100`, `100%`, `80`, `0`.

- If the reply is missing, not a number, below 0, or above 100, re-ask only this question. **No default.**
- Set `P` to that number. Pipeline uptime = `P`.
- Keep `S_up = 0` and `C_up = 0`. Label the score **user-supplied** (`valueLabel: Customer-attested` in the report JSON). Exclude `P` from weakest-link status. A value of 100 must not lift status, and a value of 0 must not by itself set Not Ready. Say in the chat reply and in `overall.note` that pipeline completion is customer-attested.
- Still report Success vs Failed vs Running from Monitor (all zeros in-window, plus any completed runs that sat outside `W`).

Skip this question when `C_up > 0`. Skip it when Job Management is absent or never authenticated after the platform OAuth sign-in — that case is pipeline uptime **Unverified**, not `P` and not 0%.
