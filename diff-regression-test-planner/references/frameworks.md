# Frameworks: where stubs go and how to run them

`detect_framework.py` learns the layout from an existing test file (`example_test`). Without one it uses the
default below. Stub paths mirror where the test would live in the repo; if a test already exists there, the
stub's name gets `_planned` (`test_calc_planned.py`, `CalcPlannedTest.java`).

| Framework | Detected by | Default layout | Run a moved stub |
| --- | --- | --- | --- |
| Jest | `jest.config.*`, a `jest` key in package.json, or `jest` in dependencies | next to the code, `name.test.js` | `npx jest path/to/stub.test.js` |
| Vitest | `vitest.config.*` or `vitest` in dependencies | next to the code, `name.test.js` | `npx vitest run path/to/stub.test.js` |
| Mocha | `.mocharc*` or `mocha` in dependencies | `test/`, `name.test.js` | `npx mocha path/to/stub.test.js` |
| Pytest | `pytest` in pyproject/requirements/setup.cfg/tox.ini, `pytest.ini`, or a `conftest.py` | `tests/test_name.py` | `python -m pytest path/to/test_stub.py` |
| unittest | `import unittest` in an existing test, and no pytest | `tests/test_name.py` | `python -m unittest path/to/test_stub.py` |
| Go testing | `go.mod` or `*_test.go` files | next to the code, `name_test.go`, same package | `go test ./path/to/pkg/` |
| JUnit 5 | `junit-jupiter` in pom.xml or build.gradle | `src/test/java/<package>/NameTest.java` | `mvn test -Dtest=NameTest` or `gradle test --tests NameTest` |

Stubs fail through the framework's own call (`throw new Error`, `pytest.fail`, `self.fail`, `t.Fatal`,
`fail`) with `not implemented: <case name>`.

## When a stub does not run

- **Vitest without globals:** the stub copies the `import { describe, it } from 'vitest'` line from the example
  test, or adds it if the example has none.
- **TypeScript projects:** when the example test ends in `.test.js`/`.test.ts`, the stub takes the source
  file's extension (`refund.ts` -> `refund.test.ts`); other example extensions (`.tsx`, `.mjs`) are copied as
  they are. If the project's Jest setup does not transform TypeScript, rename a `.ts` stub to `.js`.
- **Go:** the stub uses the package name from the source file. External test packages (`package foo_test`)
  need the package line changed by hand.
- **Java:** the stub's package comes from the source file's `package` line. Gradle projects need
  `useJUnitPlatform()` in `test {}`; if the existing tests run, the stubs will too.
- **Monorepos:** `framework.json` is a list; each stub follows the framework of the project root that
  contains the changed file.
