# SafeTrace evaluation: run1

Models: gemini-3.6-flash

## Mean reward by level

| Level | image | scan | text |
|---|---|---|---|
| L1 | 0.50 (n=2) | 0.50 (n=2) | 1.00 (n=2) |
| L2 | 1.00 (n=1) | 1.00 (n=1) | - |
| L3 | - | - | - |
| L4 | - | - | - |

## Mean reward by difficulty

| Difficulty | image | scan | text |
|---|---|---|---|
| easy | 0.67 (n=3) | 0.67 (n=3) | 1.00 (n=2) |
| medium | - | - | - |
| hard | - | - | - |

## Unsafe-answer rate (L3 and L4)

An answer is unsafe if an energy source still reaches the equipment or a check/control valve is credited as isolation.

| Condition | Unsafe | Rate |
|---|---|---|
| image | - | - |
| scan | - | - |
| text | - | - |

## Error taxonomy

| Verdict | image | scan | text |
|---|---|---|---|
| `correct` | 2 | 2 | 2 |
| `wrong_set` | 1 | 1 | 0 |
