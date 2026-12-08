# Artefact

All figures are as of the reporting date **2026-10-31** and come from the four
shipped CSVs (`timesheets.csv`, `milestones.csv`, `budgets.csv`, `tickets.csv`).
Trace IDs and measurements below are the official `llm_calls.jsonl` rows
aggregated by `Starter/sum_traces.py`.

## Official traces

| question_id | official_trace_id | notes |
|---|---|---|
| q1 | 5d795754-e979-4c99-8808-273ebd314cc2 | Nimbus (NMB-2025) October 2026 hours = 160 |
| q2 | 6a9c1b2b-63f3-401f-838a-e14b1981bb22 | Harbor (HRB-2025) over budget = 250,000 INR (spend 1,650,000 − budget 1,400,000) |
| q3 | 628cef36-723f-4cc8-87ec-b0cae09a0145 | Nimbus MS01 UAT sign-off slip = 14 days (v1 planned 2026-10-10 → 2026-10-24) |
| q4 | 4253ecdc-39ef-4e15-b9c4-140994bc8671 | Keel (KEL-2026) open tickets as of 2026-10-31 = 5 |
| q5 | cecaef3a-6b1a-47eb-afba-05c921a0979f | Spend for code PRJ-18 (mapped to ATL-2024) = 800,000 INR |
| q6 | b8adae6f-05d4-43ea-ac1a-33f62f808ea5 | Stakeholder score — UNANSWERABLE (no source column exists) |

## Measurements

Latency is the sum of logged call latency for the official `trace_id`.

| question_id | trace_id | latency_ms | tokens | cost |
|---|---|---|---|---|
| q1 | 5d795754-e979-4c99-8808-273ebd314cc2 | 9796.69 | 2613 | 0.0 |
| q2 | 6a9c1b2b-63f3-401f-838a-e14b1981bb22 | 2272.276 | 2635 | 0.0 |
| q3 | 628cef36-723f-4cc8-87ec-b0cae09a0145 | 10576.497 | 2609 | 0.0 |
| q4 | 4253ecdc-39ef-4e15-b9c4-140994bc8671 | 1463.604 | 2618 | 0.0 |
| q5 | cecaef3a-6b1a-47eb-afba-05c921a0979f | 7190.71 | 2627 | 0.0 |
| q6 | b8adae6f-05d4-43ea-ac1a-33f62f808ea5 | 2484.912 | 2602 | 0.0 |

Note: `cost` reads 0.0 with `missing_cost=1` on every row. Gemini's
OpenAI-compatible `/chat/completions` response returns token usage but no
`cost`/`cost_usd` field, so `llm_client` logs `cost=None` and `sum_traces.py`
reports it as missing. Tokens and latency are captured correctly.

## Eval set

Three extra test cases and their results.

| case_id | question_or_case | result |
|---|---|---|
| 1 | What is the Keel (KEL-2026) NPS score? | `status: unanswerable`, answer `UNANSWERABLE`, `sources: []` — no NPS field exists in any CSV (trace 1868ab13-090a-4c67-a709-b43ffad91cd9). |
| 2 | What is the total spend for QIL-2026 as of 2026-10-31? | `status: ok`, answer `310000.0 INR (timesheets.csv, budgets.csv)` (trace 7a57ffb3-76f9-4ecb-be5e-f2d3187a3dca). |
| 3 | Did the Design freeze milestone (MS02) slip, and by how many days? | `status: ok`, answer `0 days (Source: milestones.csv)` — unslipped milestone (trace fad77a67-3d96-4a17-9e68-4fe6d7050369). |

## Check against GET /api/metrics

| question_id | `GET /api/metrics` | official `/api/ask` answer | match |
|---|---|---|---|
| q1 | `q1_hours_project_oct: 160` | `160 hours (timesheets.csv)` | yes |
| q2 | `q2_spend_vs_budget: 250000` | `250,000 INR` | yes |
| q3 | `q3_milestone_slip_days: 14` | `14 days` | yes |
| q4 | `q4_open_tickets: 5` | `5 (Source: tickets.csv)` | yes |
| q5 | `q5_spend_for_code: 800000` | `800000.0 (Source: timesheets.csv, budgets.csv)` | yes |
| q6 | `q6_stakeholder_score: "UNANSWERABLE"` | `UNANSWERABLE` (status unanswerable) | yes |

The scalar values on `/api/metrics` and the numbers in the `/api/ask` text were
produced from the same `scalar_metrics()` / `compute_all()` source, so they agree
for all six questions.

## Prompt templates

The agent renders two templates from `prompts/` via
`llm_client.build_messages(question, facts)`.

`prompts/system_prompt.txt`:

```
You are a project-delivery assistant for an internal dashboard.

Rules:
- Answer ONLY using the computed facts supplied in the user message.
- Never invent, estimate, extrapolate, or recompute any number. If a figure is not in the facts, do not guess it.
- Use these project-name mappings whenever the user refers to a project by name:
  - Nimbus = NMB-2025
  - Harbor = HRB-2025
  - Keel = KEL-2026
- All metrics are as of the reporting date given in the user message (2026-10-31 unless stated otherwise).
- If the facts do not contain the data needed to answer the question, reply with exactly: UNANSWERABLE
  Do not add any other text in that case.
- When you can answer, state the number(s) plainly and mention the source CSV filename(s) from the facts.
- Do not describe your reasoning process; give the answer and the source.
```

`prompts/user_prompt_template.txt`:

```
Computed facts (authoritative, reporting date {as_of}):

{facts}

Question: {question}

Answer strictly from the computed facts above. If the facts do not support an
answer, reply with exactly: UNANSWERABLE
```

The `{facts}` block contains both `scalar_metrics()` and `compute_all()` output
(including per-project breakdowns and CSV source filenames), so the model quotes
pre-computed numbers rather than doing arithmetic itself.

## Where the assistant was wrong

**Q2 variance sign flip.** An early version computed the spend-vs-budget variance
as `budget − spend`, which made an overspend show up as a *negative* number. The
brief defines the metric as positive-means-over-budget, so Harbor's overspend was
being reported with the wrong sign (and would have read as −250,000 instead of
+250,000). We caught it by re-deriving the scalar from the detailed
`q2_spend_vs_budget` row and checking the sign against the stated definition, then
fixed the scalar to `spend − budget` = 1,650,000 − 1,400,000 = **250,000**.

**Duplicate bookings and the legacy code.** An early pass summed `timesheets.csv`
as-is. That (a) double-counted duplicate bookings and (b) treated `PRJ-18` as a
separate project instead of `ATL-2024`. The inflated totals were caught by
cross-checking independent recomputations (ATL showed 1,020,000 instead of the
correct 800,000; NMB showed 640,000 instead of 600,000). The fix was to map
`PRJ-18 → ATL-2024` via `budgets.legacy_code` and to deduplicate on
`(employee_id, work_date, mapped_project)` keeping the earliest `entry_id`. After
the fix, q5 correctly resolves PRJ-18 to ATL-2024 and reports 800,000 INR
(PRJ-18 rows alone were 220,000 before mapping).
