# Releasing joinwright-docker

Only the maintainer releases.

1. In a PR, set the new version in `pyproject.toml` (`uv version X.Y.Z`), and in
   `CHANGELOG.md` rename *Unreleased* to `## X.Y.Z - YYYY-MM-DD`. Merge it.
2. Optional dry run: *Actions → Release → Run workflow* on `main` uploads to TestPyPI. It accepts each
   version only once.
3. On GitHub, *Releases → Draft a new release*, with a new tag `vX.Y.Z` on `main`. Publishing it starts
   [the workflow](.github/workflows/release.yml), which uploads to PyPI.

A version on PyPI can't be replaced. If one is broken, yank it and release another.

## One-time setup

The workflow uses PyPI's [Trusted Publishing](https://docs.pypi.org/trusted-publishers/), so there's no
token to store.

1. On GitHub, under *Settings → Environments*, create `pypi` with yourself as a required reviewer, and
   `testpypi`.
2. On pypi.org and test.pypi.org, add a trusted publisher for the project: this repository, workflow
   `release.yml`, and environment `pypi` or `testpypi`.
