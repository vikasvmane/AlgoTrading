# Project guidance

- Keep `README.md` accurate as the user-facing project guide.
- When changing app features, screens, scanner behavior or defaults, data sources, API routes, security behavior, dependencies, setup, or run commands, update the corresponding README sections in the same change.
- Keep the README architecture diagram, project tree, API reference, and troubleshooting guidance aligned with the actual code.
- Keep `FUTURE_PLAN.md` as the home for unimplemented roadmap work. When a roadmap item starts, mark it In progress. When it is implemented and checked, document the user-facing behavior, setup, and API changes in `README.md` in the same change and mark only that completed item Done in the plan. Leave unfinished work in the plan.
- Never copy API secrets, request tokens, access tokens, or the contents of `credentials.txt` into source code, documentation, logs, or example files.

- For every change that affects a visible screen, interaction, or theme, add or update browser UI tests and README screenshots for each affected page and responsive layout. Run `cd frontend && npm run test:ui` before considering the UI change complete, and update the README if the test workflow changes.
