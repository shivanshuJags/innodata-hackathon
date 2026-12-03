# Add a `Duration` parameter type to Click

The repository at `/app` is the Click command-line library. Add a new parameter type, `click.Duration`, that lets a command accept human-readable durations such as `--timeout 1h30m` and receive a `datetime.timedelta`.

## Requirements

### Public API

- Add `Duration` to `click/types.py` as a subclass of `click.ParamType`, and export it from the top-level package so `click.Duration` works.
- Constructor: `Duration(min=None, max=None)`. Both are optional `datetime.timedelta` values that set **inclusive** bounds.
- The type's `name` is `"duration"`, so help output shows the option as `--timeout DURATION`.
- `repr(click.Duration())` returns `"Duration"`.
- `to_info_dict()` returns the standard keys plus `min` and `max`, for example `{"param_type": "Duration", "name": "duration", "min": None, "max": None}`.

### Accepted input

`convert(value, param, ctx)` must accept:

1. **`datetime.timedelta`**: returned unchanged (the same object).
2. **`int` or `float`**: a number of seconds. Negative numbers are invalid.
3. **Strings**: leading and trailing whitespace is ignored. Then either:
   - a bare non-negative number such as `90` or `2.5`, meaning seconds; or
   - one or more components, each a non-negative number (integer or decimal, such as `1.5`) **immediately** followed by a unit:

     | Unit | Meaning |
     |---|---|
     | `w` | weeks |
     | `d` | days |
     | `h` | hours |
     | `m` | minutes |
     | `s` | seconds |
     | `ms` | milliseconds |

     Units are case-insensitive. Each unit may appear at most once, and units must appear from largest to smallest (`w`, `d`, `h`, `m`, `s`, `ms`). Whitespace may separate components. Examples: `90s`, `1h30m`, `1.5h`, `2d 4h`, `1w2d3h4m5s6ms`, `250ms`.

### Errors

Fail through `self.fail(...)`, so a command-line user gets Click's normal usage error (exit code 2):

- Any input that does not follow the rules above (including an empty string, unknown units, repeated or out-of-order units, negative values, or whitespace between a number and its unit) fails with the message `{value!r} is not a valid duration.`, where `value` is the original input. For example: `'soon' is not a valid duration.`
- A duration below `min` fails with `{duration} is shorter than the minimum {min}.`
- A duration above `max` fails with `{duration} is longer than the maximum {max}.`

In both bound messages, `{duration}` and `{min}`/`{max}` are formatted with `str()` of the `timedelta`, for example `2:00:00 is longer than the maximum 1:00:00.` Bounds apply to every kind of input, including `timedelta` values.

### Compatibility

- The type must work for options, defaults given as strings, and values read from environment variables.
- Do not add new third-party dependencies. Click's existing tests must keep passing.
