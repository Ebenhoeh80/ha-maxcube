# Contributing

Thanks for contributing to `ha-maxcube`.

## Before opening a pull request

- Keep changes focused and aligned with the existing integration structure.
- Add or update tests for behavior changes.
- Run the checks used by CI before opening a PR:

```bash
python -m ruff check custom_components tests
python -m pytest -q
```

## Pull requests

- Describe the problem, the change, and verification evidence.
- Do not include secrets, private device identifiers, or account data.
- For release-related changes, keep `custom_components/maxcube_local/manifest.json`, changelog, and release notes aligned.
