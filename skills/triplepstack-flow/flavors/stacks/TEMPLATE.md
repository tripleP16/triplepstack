---
# Save a copy as ~/.triplepstack/flavors/<stack>.md for all your projects,
# or as .triplepstack/flavors/<stack>.md inside one project, which wins.
# A file with the same name as a built-in one replaces it.
#
# It loads when 'version' finds the package, or when any 'match' rule fits:
#   version: npm:vue | pypi:django | gem:rails | python | go | dart | flutter | rust | java | dotnet
#   checked: the newest version you checked this advice with
#   news: where to read what changed after that
#   match paths are from the project root: 'Cargo.toml' fits only the root one,
#   '**/Cargo.toml' fits any depth, and '*' may cross folders ('*.csproj' fits api/Api.csproj).
#   Leave out 'version' for a stack with no package to read; then only 'match' loads it.
version: npm:example-framework
checked: 1.0
news: https://example.com/changelog
match:
  - example.config.ts
  - package.json contains "example-framework"
---
# <Stack>

Keep it short. Add a line only after an agent got it wrong without it. Leave out general advice and what a linter already catches.

## Check with
Lint, types, tests, build, run, record a video

## Avoid, and do this instead
- **The mistake.** What goes wrong. What to do.

## Before 2.0
Only shown to older projects

## From 2.0
Only shown to this version and newer ones

## From 2.0, before 3.0
Only shown in between
