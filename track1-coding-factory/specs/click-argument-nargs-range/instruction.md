Add `min_args` and `max_args` validation parameters to `click.Argument` for variadic positional arguments.

### Public API & Signatures
- `Argument.__init__` accepts two optional keyword parameters:
  - `min_args: int | None = None`
  - `max_args: int | None = None`
- `Argument` stores these parameters on `self.min_args` and `self.max_args` attributes.

### Initialization Validation
- If `min_args` or `max_args` is specified (i.e. not `None`) when `nargs` is a fixed integer `<= 1` (specifically `0 <= nargs <= 1`), `Argument.__init__` raises a `ValueError`.
- `min_args` and `max_args` are supported when `nargs` is variadic (i.e. `nargs < 0` such as `-1`, or `nargs > 1`).
- If both `min_args` and `max_args` are provided and `min_args > max_args`, `Argument.__init__` raises a `ValueError`.

### Runtime Validation
- During `Argument.process_value(ctx, value)`:
  - When `nargs < 0` or `nargs > 1`, check the length of the processed sequence (`actual_count = len(value)`).
  - If `min_args` is set and `actual_count < min_args`, raise:
    `click.BadArgumentUsage(f"Argument '{self.name}' requires at least {min_args} values, but got {actual_count}.", ctx=ctx)`
  - If `max_args` is set and `actual_count > max_args`, raise:
    `click.BadArgumentUsage(f"Argument '{self.name}' requires at most {max_args} values, but got {actual_count}.", ctx=ctx)`
