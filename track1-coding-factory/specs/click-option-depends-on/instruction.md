# Feature: Option `depends_on` Prerequisite Check

Add support for specifying option prerequisites via a new `depends_on` parameter on `click.Option` and `@click.option`.

## Specification

### 1. `Option` Initialization & API
- `click.Option` (and `@click.option`) accepts a `depends_on` parameter:
  - `depends_on: str | cabc.Sequence[str] | None = None`
- The value is stored on the `Option` instance as `self.depends_on: list[str]`:
  - If `depends_on` is a `str` (e.g. `depends_on="output"`), it is stored as `["output"]`.
  - If `depends_on` is a sequence of strings (e.g. `depends_on=["output", "config"]`), it is stored as a list of strings `["output", "config"]`.
  - If `depends_on` is `None` (or omitted), `self.depends_on` is `[]`.
- Add `.. versionadded:: 8.6` to the `Option.__init__` docstring for `depends_on`.

### 2. Validation & Parse Behavior
During parameter processing in `Option.handle_parse_result`:
1. If `self.depends_on` is non-empty:
   - Check that every dependent option referenced in `self.depends_on` exists as a parameter on the command (`ctx.command.get_params(ctx)`). An option matches if `dep_name` equals `param.name`, is in `param.opts` or `param.secondary_opts`, or matches `param.name` when stripping leading dashes (`dep_name.lstrip("-").replace("-", "_")`).
   - If any `dep_name` in `self.depends_on` cannot be found among the command's parameters, raise a `ValueError(f"Option '{opt_name}' depends on unknown option '{dep_name}'.")` during parameter processing, where `opt_name` is `self.opts[0]` (or `self.name` if `self.opts` is empty).
2. When the option with `depends_on` is explicitly provided by the user (i.e. its parameter source in `ctx` is not `ParameterSource.DEFAULT`, such as `COMMANDLINE`, `ENVIRONMENT`, `DEFAULT_MAP`, or `PROMPT`):
   - Verify that all options listed in `self.depends_on` were also explicitly provided (parameter source is not `ParameterSource.DEFAULT`).
   - If a dependent option fell back to its parameter `default` (or was not specified at all), its parameter source is `ParameterSource.DEFAULT` and it is considered missing.
   - If any required dependent option is missing and `ctx.resilient_parsing` is `False`, raise `click.BadOptionUsage(opt_name, f"Option '{opt_name}' requires option '{missing_option}' to be specified.", ctx=ctx)`, where `opt_name` is `self.opts[0]` (or `self.name` if `self.opts` is empty) and `missing_option` is the string as specified in `depends_on`.
   - If multiple dependent options are missing, the error is raised for the first missing dependent option encountered in `self.depends_on` order.

### 3. Documentation & Changelog
- Update `CHANGES.md` under a new `## Version 8.6.0` heading at the top of the file.
