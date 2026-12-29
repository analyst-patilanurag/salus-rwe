# Salus RWE

Treatment patterns in type 2 diabetes on synthetic OMOP data.

**Question:** among adults with type 2 diabetes on metformin, do patients who add an SGLT2 inhibitor
stay on treatment longer than those who add a DPP-4 inhibitor?

A new-user, active-comparator cohort study, plus a Claude-powered assistant that answers
plain-English questions about it. All data is synthetic and public.

**Status:** project setup. No data or results yet; see [docs/progress.md](docs/progress.md).

## Setup

Requires [uv](https://docs.astral.sh/uv/).

```
uv sync
uv run pytest -q
uv run ruff check .
```

The assistant reads `ANTHROPIC_API_KEY` from the environment. To use a file instead, copy
`.env.example` to `.env` and run commands with `uv run --env-file .env ...`.

## Layout

| Folder | Contents |
| --- | --- |
| `data/` | Scripts to generate, convert and load the data |
| `concepts/` | Concept set definitions and the queries that built them |
| `analysis/` | One module per analysis step |
| `assistant/` | Assistant tools, system prompt and eval set |
| `app/` | Streamlit app |
| `tests/` | pytest tests |
| `docs/` | Progress, design decisions, results |
