# Approach

## Scope

We answer the six project-delivery questions (q1–q6) as of the reporting date
2026-10-31, drawn from the four shipped CSVs (timesheets, milestones, budgets,
tickets). Where the files do not contain the data needed — for example Q6
(stakeholder score), for which no source column exists — we return
"UNANSWERABLE" instead of guessing. All questions are also answered only for the
codes/values actually present; no project names exist in the data.

## Pattern and why

We use a deterministic "compute-then-narrate" pattern: all figures are computed
and verified in Python first, and only then handed to `llm_client.py`, so the LLM
never invents numbers. Data is cleaned and joined before any computation:

- Map the legacy code `PRJ-18` to `ATL-2024` using `budgets.legacy_code`.
- Remove duplicate bookings (same employee, date, and project) by keeping the row
  with the earliest `entry_id`.
- Convert `unit=day` rows to hours at 8 hours per day.
- Filter by the 2026-10-31 cutoff (`work_date <= as of`, ticket event order,
  latest budget version with `effective_from <= as of`, milestone slip vs. the
  version-1 planned date).

The verified figures are then passed to `llm_client.complete()`, which logs each
call with `trace_id`, latency, tokens, and cost for the artefact.

## Eval plan

- Check each computed figure against the CSV ground truth (independent
  recomputation / spot checks).
- Test UNANSWERABLE cases (e.g. Q6, and any request for data not in the files)
  return the UNANSWERABLE marker rather than a fabricated value.
- Use `sum_traces.py` to check latency and token/cost per `trace_id`.
- Verify `/api/metrics` and `/api/ask` return the exact same numbers for every
  question.
