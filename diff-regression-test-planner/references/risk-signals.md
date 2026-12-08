# Risk signals

`risk.py` scores each changed file (an "area"). Points add up to at most 10.

| Signal | Points | Fires when | Blind spots |
| --- | --- | --- | --- |
| RS-01 | +3 | A keyword appears as a whole word (plural allowed) in the file path or a changed line. Categories: money (`payment`, `wallet`, `ledger`), auth (`auth`, `role`, `permission`, `password`, `token`), pii (`kyc`, `email`, `phone`). Recorded as `RS-01:<category>`; +3 once even if several categories match. | Words are split on camelCase, snake_case, kebab-case and `/`, so `processPayment` matches but `authenticate`, `tokenizer` and `emailer` do not. Money code that never says payment, wallet or ledger (e.g. `transfer`, `payout`) is not caught. |
| RS-02 | +2 | The path is a migration (`migrations/`, `*.sql`), a schema (`schema.*`) or an OpenAPI/Swagger file, or a changed line defines a route (Express/Fastify `router.post(`, Flask/FastAPI `@app.get`, Spring `@PostMapping`, JAX-RS `@GET`, Go `http.HandleFunc`, chi/echo/gin `r.Get(` / `e.POST(`, Django `path('...')`). | GraphQL resolvers, gRPC `.proto` changes and routes registered from config files are not detected. |
| RS-03 | +2 | A coverage file was given and an added line has 0 hits, or the source file is missing from the report. | Only added lines count. Lines the report does not list (declarations, braces) are treated as not executable. Coverage from an older commit can be out of line with the diff. |
| RS-04 | +1 | An added line starts a branch: `if`, `else if`, `elif`, `switch`, `case`, `default:`, `try`, `catch`, `except`, `match`, `select`. Lines that were only moved (same text on the removed side) do not count. | Ternaries, `&&`/`||` short-circuits, guard clauses inside expressions and comprehensions with `if` are not counted. |
| RS-05 | +1 | A changed (added or removed) line contains `catch`, `except`, `err != nil`, `retry` or `retries`. Moved lines do not count. | Error handling through return values in other styles (e.g. `Result`, `Either`) is not detected. |
| RS-06 | +1 | `--repo` is a git checkout and the file changed 5+ times in the last 90 days. | Skipped (and listed in `skipped_signals`) when there is no git history, e.g. a bare `.patch`. Renamed files lose their history. |
| RS-07 | score 0 | The file is documentation (`*.md`, `*.rst`, `*.txt`, `*.adoc`, anything under `docs/`), or ignoring comments, blank lines and whitespace, the removed and added code are the same text in the same order. | Comment detection is by line prefix (`//`, `#`, `/*`, `*`, `--`, `<!--`), so Python docstrings count as code. A `#` line in a language where `#` is not a comment (C preprocessor, JS private fields) is read as a comment. |

Reordering statements is a code change (it can change behaviour), so it never counts as RS-07. Re-indenting
and re-wrapping a call over several lines do count as formatting.

The plan shows which RS-01 word matched ("touches auth or permissions (token)"), so a reader can tell a real
auth change from a word in a string such as `token-signing`.

Changed test files are not scored: they are listed under `test_files` so you can read them and avoid planning
cases they already cover. Binary files are listed under `ignored_files` and not scored.
