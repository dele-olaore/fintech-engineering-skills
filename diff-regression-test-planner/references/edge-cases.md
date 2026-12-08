# Edge-case checklist

Use the categories that fit the change. Each line gives what to try and an example case name. Prefer one case
per category that matters over many cases in one category.

| Category | Try | Example case name |
| --- | --- | --- |
| Boundaries | 0, 1, the maximum, maximum + 1; first and last item; exactly at a limit | "accepts a transfer exactly at the daily limit", "rejects one unit over the daily limit" |
| Empty and null | empty string, empty list, missing field, `null`/`None`/`nil`, zero-length file | "returns an empty summary for no rows" |
| Duplicates | the same item twice in a list; the same ID submitted twice | "ignores a repeated webhook event ID" |
| Wrong type | string where a number is expected, float where an integer is expected, wrong enum value | "rejects an amount sent as a string with a comma" |
| Unicode and long strings | names with accents, emoji, right-to-left text; strings at and over the column length | "stores a 255-character name and rejects 256" |
| Time | timezone of the server vs the user, DST changes, month and year ends, leap day, clock in the past | "counts a 23:30 WAT payment on the same business day" |
| Concurrency | the same request twice at once; two writers on one record; a retry while the first try is still running | "two simultaneous withdrawals cannot both pass the balance check" |
| Downstream failure | timeout, 5xx, malformed response, partial success, slow response, the call succeeding after we gave up | "marks the payout pending, not failed, when the provider times out" |
| Permissions | no session, expired token, wrong role, another tenant's or user's record | "a member cannot read another member's statement" |
| Money | minor units vs major units, rounding at half, currency mismatch, negative amounts, very large amounts | "rounds 0.005 using the configured mode on the total, not per line" |

## Matching case types to depth

- **unit**: one function, inputs to outputs, no I/O. Boundaries, empty, wrong type and money rounding usually
  live here.
- **integration**: the route, job or query end to end with a real or in-memory database and stubbed external
  services. Use it for "stores X and returns Y", permissions on a route, and migrations.
- **negative**: the input or state the change must refuse. Every 7+ area needs at least one.
- **edge**: an unusual but valid input from the table above. Every 4–6 area needs at least one.

## Signs a case is not worth writing

- It only re-checks what the type system or compiler already guarantees.
- It tests the framework or library, not this change.
- It duplicates an existing test the developer already has for the same behaviour (check the example test
  file and neighbours before planning).
