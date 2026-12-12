# Contributing

Thanks for helping out. Run the tests with `pytest` (no network needed); see
the README's [Development](README.md#development) section for setup and for how
to add a tool.

## Versioning: what to do in your PR

**Don't bump the version.** Maintainers do that when cutting a release, so
concurrent PRs don't conflict over `pyproject.toml`. Instead, describe your
change in `CHANGELOG.md` under `## [Unreleased]`:

1. Add a bullet under the right heading, creating the heading if it's missing:
   `### Added`, `### Changed`, `### Fixed` or `### Security`. Keep them in that
   order.
2. Write it for someone who uses the server, not for someone reading the diff:
   say what behaves differently and why it matters.
3. Don't touch the `## [x.y.z]` sections or the links at the bottom of the file.

Most merge conflicts in this repo are two PRs adding bullets under
`[Unreleased]` at the same time. Keep both sets of bullets when you resolve one.

### Which kind of change is it?

The maintainer picks the release number from what has accumulated under
`[Unreleased]`, but it helps to know where your change lands (details in the
[changelog header](CHANGELOG.md)):

| Your change | Release |
|---|---|
| A tool is removed or renamed, a tool's parameters or result shape change incompatibly, or a config variable changes meaning | **Major** |
| New tool, new optional parameter, new service | **Minor** |
| Bug fix, security fix that keeps the result shape, docs | **Patch** |

If your change is a breaking one, say so in the PR description so it isn't
missed.

## How releases happen (for maintainers)

See [Versioning and releases](README.md#versioning-and-releases). In short:
a release PR bumps `[project].version` and renames `[Unreleased]` to
`## [x.y.z] - date`, then the merge commit is tagged `vX.Y.Z`. CI fails if
`pyproject.toml` has a version with no changelog section, and the Release
workflow fails if the tag and `pyproject.toml` disagree.

## Before you open the PR

- [ ] Tests added or updated, and `pytest` passes
- [ ] `CHANGELOG.md` has a bullet under `[Unreleased]`
- [ ] Version in `pyproject.toml` left alone
