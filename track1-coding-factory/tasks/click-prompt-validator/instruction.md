# Feature: Input Validator for `click.prompt`

Add a way to validate a prompted value with a custom callable, re-prompting until the value is accepted.

### Public API

`click.prompt` in `src/click/termui.py` gains two new optional keyword parameters:
- `validator`: a callable that takes the converted input value and returns `bool` (`True` if valid, `False` otherwise).
- `error_message`: the `str` message shown when validation fails. When it is `None` (the default), the message is `"Invalid input."`, marked for translation as `_("Invalid input.")`.

### Function Signatures and Overloads

Add both parameters to every `@t.overload` of `click.prompt` and to its implementation:
```python
    validator: t.Callable[[V], bool] | None = None,
    error_message: str | None = None,
```
In the overload that returns `str`, the validator type is `t.Callable[[str], bool] | None`.

### Behaviour

1. The input is read and type-converted first (with `value_proc` or `type`), exactly as today. Type conversion errors keep their current handling.
2. If `validator` is given, it is called with the converted value.
3. If it returns `False`, print `Error: <message>` with `echo(..., err=err)`, then prompt again. Repeat until the validator returns `True`.
4. Validation happens before any confirmation prompt. When `confirmation_prompt` is set, an invalid value is rejected without asking for confirmation; only a value that passed validation is confirmed.
5. A default value that fails validation is rejected like typed input.
6. `click.confirm` is unchanged.
