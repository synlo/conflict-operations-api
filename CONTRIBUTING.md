# Contributing

Choose the closest path to your question.

- **Playing on Everon** · [Report a gameplay problem](https://github.com/synlo/conflict-operations-api/issues/new?template=gameplay.yml) with the platform, approximate time, action and result.
- **Working on the tools** · [Send a small reproduction](https://github.com/synlo/conflict-operations-api/issues/new?template=bug_report.md). Include the command, exit code and relevant JSON fields.
- **Planning a larger change** · [Start a discussion](https://github.com/synlo/conflict-operations-api/discussions) or [propose a feature](https://github.com/synlo/conflict-operations-api/issues/new?template=feature_request.md).

## Test a contribution

From a source checkout with Python 3.11+ run the following. These checks use fictional data.

```sh
python -m examples.field_lab
python -m unittest discover -s tests
```

Include a failing case and a passing control for behavior changes. Update the [field guide](docs/field-guide.md), [API schema](docs/openapi.json) or [modding examples](docs/reforger.md) when their interface changes. State which checks need a game client or a second player.

The [public file list](.github/scripts/check_public_docs.py) is explicit. For a new file, review its entire contents and add just its path to the list. Stage the intended files and check the index before submitting.

```sh
git diff --cached --check
python .github/scripts/check_public_docs.py
```

Keep tokens, private messages, raw logs, game packages, deployment information, player identifiers and copied third-party assets out of submissions. Use [the private reporting process](SECURITY.md) for sensitive issues.

## Contributor agreement

You keep copyright in your contribution. To allow the project owner to maintain, distribute and license the software, a contribution requires the following agreement.

> I have the right to submit this contribution. I grant the Conflict Operations project owner (synlo) a perpetual, worldwide, non-exclusive, royalty-free, irrevocable right to use, reproduce, modify, distribute, sublicense and relicense this contribution, including under commercial terms. I grant any patent rights I control that are necessarily infringed by use of this contribution as submitted, on the same basis. I have identified any third-party material and its terms.

Include the sentence **I accept the Conflict Operations Contributor Agreement 1.0** in your pull request if you agree. Every author must assent before merge. Contributions lacking agreement stay unmerged. The [community license](LICENSE) governs use of this distribution.
