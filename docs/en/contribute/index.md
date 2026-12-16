# Contributions Guide

[中文](../../zh_CN/contribute/index.md)

We welcome contributions to ESP-Mosaico Utils!

## How to Contribute

Contributions to ESP-Mosaico Utils - fixing bugs, adding features, adding
documentation - are welcome. We accept contributions via
[GitHub Pull Requests](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/proposing-changes-to-your-work-with-pull-requests/about-pull-requests).

Fork the repository and create a branch from `main`. Keep each pull request
focused on one change; split unrelated work into separate pull requests. Write
English commit messages that describe the change and its motivation, and
explain in the pull request description why the change is needed and how you
verified it.

## Before Contributing

Before sending us a Pull Request, please consider this list of points:

- Read [AGENTS.md](../../../AGENTS.md) for the repository rules and
  [WORKFLOW.md](../../../WORKFLOW.md) for the local check matching the owner
  you changed.
- Have you run the smallest existing check for your change? Tools, Shared,
  ESP-Iris and Workbench each have their own tests; documentation-only changes
  need no build.
- Is each pull request focused on one logical change, with unrelated edits in
  separate pull requests?
- Are comments, documentation and commit messages written in clear English,
  with no spelling or grammar errors?
- Is any changed public API, protocol identifier or ABI kept stable unless the
  change requires a migration?
- Does a UI change include the relevant native scenario or Workbench test?
- Is the contribution entirely your own work, or already licensed under a
  compatible open source license? See the Legal Part below.
- If you are unsure about any of these points, please open the Pull Request
  anyhow and then ask us for feedback.

## Pull Request Process

After you open the Pull Request, there will probably be some discussion in the
comments field of the request itself.

CI runs the repository layout check, host tests, quality checks, frontend tests
and the firmware build matrix. Keep the checks green; maintainers review the
change before it is merged into `main`.

## Legal Part

Before a contribution can be accepted, you will need to sign our
[Contributor Agreement](contributor-agreement.md). You will be prompted for
this automatically as part of the Pull Request process: the hosted CLA
Assistant comments on your pull request with a link to sign, and signing once
covers all of your future contributions. You keep the copyright on your
contributions.

See [LICENSES.md](../../../LICENSES.md) for the licensing status of this
repository.
