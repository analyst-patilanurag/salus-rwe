# Decisions

Design choices and the reason for each, with a published source where there is one.

## Setup

- **matplotlib, not plotly.** The stack allowed either. lifelines already depends on matplotlib, and
  static figures work in the README and results page as well as the app.
- **Application, not a package.** Modules are imported from the repo root (`package = false`), so
  there is nothing to build or install when the app is deployed.
- **Locked dependencies.** `uv.lock` is committed so results can be reproduced with the same versions.
