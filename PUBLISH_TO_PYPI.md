# PyPI release checklist (maintainers)

This project is prepared as `pyradgui-web` version `2.0.0a2`.

## Before upload

1. Confirm that `pyradgui-web` is available on PyPI. Project names are claimed by the first successful upload; a web search result is not a reservation.
2. Test clean installation on supported Python 3.10 and 3.11 environments, including the PyRadiomics build prerequisite described in `INSTALLATION.md`.
3. Run `python -m pytest -q` and validate extraction against reference images/masks.
4. Confirm contributor/organization authority to publish under the chosen PyPI and GitHub accounts.

## Build and inspect distributions

```bash
python -m pip install --upgrade build twine
python -m build
python -m twine check dist/*
```

## Upload to TestPyPI first

```bash
python -m pip install --upgrade twine
python -m twine upload --repository testpypi dist/*
```

Test in a clean environment. PyRadiomics' native extension means a successful upload alone does not prove installation on every Python/OS combination.

## Production publishing

Prefer PyPI Trusted Publishing configured in the PyPI project settings and a protected GitHub Actions release workflow. Do not commit API tokens. For a one-time manual upload, use a PyPI API token with Twine and enter it securely when prompted.

The GitHub Actions workflow in `.github/workflows/publish.yml` runs on version tags. Configure the matching Trusted Publisher (repository, workflow filename and `pypi` environment) in PyPI before using it.
