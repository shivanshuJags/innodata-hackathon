Add support for option help groups in Click to organize options into custom categorized sections in help output.

### Specification

1. **Option `help_group` Parameter**:
   - `click.Option` must accept an optional `help_group` keyword parameter (type `str | None`, defaulting to `None`).
   - Store `help_group` on the `Option` instance as `option.help_group`.
   - The `@click.option(...)` decorator must accept `help_group` and pass it through to `Option`.

2. **Help Formatting in `Command.format_options(ctx, formatter)`**:
   - Collect options by their `help_group` attribute.
   - Options where `help_group` is `None` (ungrouped options, including the default `--help` option) are formatted under the standard `Options:` section heading (`_("Options")`).
   - Options assigned a string `help_group` are formatted under a section heading matching `{help_group}:` (e.g., `help_group="Output Options"` yields section header `Output Options:`).
   - Option sections must be rendered in the order that their help groups are first encountered in parameter declaration order (`Command.get_params(ctx)`).
   - Hidden options (where `param.get_help_record(ctx)` returns `None`) and positional arguments are excluded from option sections. If all options in a group are hidden or omitted, that section heading must not be rendered.
