# CI/CD: test, package and distribute with GitHub Actions

This sets up two workflows:

- **CI** runs on every push and pull request. It checks the code and builds the package.
- **Release** runs when you push a version tag such as `v0.1.0`. It tests, builds, and publishes a GitHub release that people can install from.

Do parts 1 to 3 first. Part 4 (PyPI) is optional.

## 1. Before you start

- [ ] Add a `LICENSE` file. Without one, nobody else has permission to use your code. On GitHub: **Add file → Create new file**, name it `LICENSE`, then **Choose a license template**. MIT is a common, simple choice.
- [ ] Check that everything in `tests/fixtures/` is fine to share. If the repository is public, so are those screenshots, including old ones in the git history.
- [ ] Check that this passes on your machine:

```bash
.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/pytest
```

## 2. Add the CI workflow

Create `.github/workflows/ci.yml`:

```yaml
name: CI

on:
  push:
    branches: [master]
  pull_request:

permissions:
  contents: read

jobs:
  test:
    runs-on: ubuntu-latest
    strategy:
      fail-fast: false
      matrix:
        python-version: ["3.11", "3.14"]
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-python@v7
        with:
          python-version: ${{ matrix.python-version }}
          cache: pip
          cache-dependency-path: pyproject.toml
      - run: pip install -e ".[dev]"
      - run: ruff check .
      - run: ruff format --check .
      - run: pytest
      - name: Check that the package builds and its command runs
        run: |
          python -m build
          pip install --force-reinstall --no-deps dist/*.whl
          cd / && screen-ocr --version
```

No screen or clipboard is needed, because the tests fake both.

Commit it on a branch, push, and open a pull request:

```bash
git switch -c ci
git add .github/workflows/ci.yml
git commit -m "Add CI workflow"
git push -u origin ci
```

The result appears at the bottom of the pull request and in the **Actions** tab. Merge once it is green.

**Recommended:** stop broken code reaching `master`. Go to **Settings → Rules → Rulesets → New branch ruleset**, target the default branch, turn on **Require status checks to pass**, and add `test (3.11)` and `test (3.14)`.

## 3. Add the release workflow

Create `.github/workflows/release.yml`:

```yaml
name: Release

on:
  push:
    tags: ["v*"]

permissions:
  contents: read

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-python@v7
        with:
          python-version: "3.14"
      - name: Check that the tag matches the version in pyproject.toml
        run: |
          version=$(python -c "import tomllib; print(tomllib.load(open('pyproject.toml', 'rb'))['project']['version'])")
          if [ "$GITHUB_REF_NAME" != "v$version" ]; then
            echo "The tag is $GITHUB_REF_NAME but the version is $version"
            exit 1
          fi
      - run: pip install -e ".[dev]"
      - run: ruff check .
      - run: pytest
      - run: python -m build
      - uses: actions/upload-artifact@v7
        with:
          name: dist
          path: dist/
          if-no-files-found: error

  github-release:
    needs: build
    runs-on: ubuntu-latest
    permissions:
      contents: write
    steps:
      - uses: actions/download-artifact@v8
        with:
          name: dist
          path: dist/
      - run: gh release create "$GITHUB_REF_NAME" dist/* --generate-notes --verify-tag
        env:
          GH_TOKEN: ${{ github.token }}
          GH_REPO: ${{ github.repository }}
```

Merge it to `master` through a pull request, as before. It does nothing until you push a tag, and it needs no passwords: GitHub provides the token.

### Make a release

1. Change `version` in `pyproject.toml`, for example to `0.2.0`, and merge that to `master`. For the very first release, `0.1.0` is already set.
2. Tag that commit and push the tag:

   ```bash
   git switch master && git pull
   git tag v0.1.0
   git push origin v0.1.0
   ```

3. Watch the **Actions** tab. When it finishes, the release is on the repository's **Releases** page, with a `.whl` file attached.

If it fails before the release is created, fix the problem on `master`, then move the tag:

```bash
git tag -d v0.1.0 && git push origin :refs/tags/v0.1.0
git tag v0.1.0 && git push origin v0.1.0
```

Once a version is published, don't reuse its number. Release a new one instead.

### How people install it

On Ubuntu with GNOME:

```bash
sudo apt install pipx wl-clipboard python3-tk
pipx install https://github.com/Ryan-McRae/ScreenOCR/releases/download/v0.1.0/screen_ocr_clipboard-0.1.0-py3-none-any.whl
screen-ocr --install-shortcut
```

This link only works for other people if the repository is public. The install is about 400 MB, mostly the OCR engine and its dependencies.

## 4. Optional: publish to PyPI

This shortens the install to `pipx install screen-ocr-clipboard`. PyPI is public and permanent: a version can be deleted, but its number can never be used again.

The name `screen-ocr-clipboard` was free on 30 December 2026. A different project called `screen-ocr` already exists, so don't shorten the package name.

1. Create an account at <https://pypi.org> and turn on two-factor authentication.
2. Go to **Your account → Publishing** and add a pending GitHub publisher:
   - PyPI project name: `screen-ocr-clipboard`
   - Owner: `Ryan-McRae`
   - Repository name: `ScreenOCR`
   - Workflow name: `release.yml`
   - Environment name: `pypi`
3. On GitHub, go to **Settings → Environments → New environment** and name it `pypi`. Add yourself under **Required reviewers**, if your plan offers it, so that nothing is published until you approve it.
4. Add this job to the end of `release.yml`, indented to match the other jobs:

```yaml
  pypi:
    needs: build
    runs-on: ubuntu-latest
    environment: pypi
    permissions:
      id-token: write
    steps:
      - uses: actions/download-artifact@v8
        with:
          name: dist
          path: dist/
      - uses: pypa/gh-action-pypi-publish@release/v1
```

There is no API key to store: PyPI recognises the workflow itself. The next version tag you push will publish to both places.

## If something goes wrong

- **CI fails but it passes on your machine:** open the failed step in the **Actions** tab. Often a file was never committed, or a newer version of a dependency was installed.
- **"The tag is … but the version is …":** the version in `pyproject.toml` wasn't changed before tagging.
- **PyPI says the publisher is invalid:** the owner, repository, workflow and environment names must match step 2 exactly.
- **PyPI says the file already exists:** that version is already published. Raise the version and tag again.
