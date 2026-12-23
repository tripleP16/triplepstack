# Changelog

All changes that matter to someone who uses this skill. Versions follow [Semantic Versioning](https://semver.org). What that means for a skill is in the [README](README.md#versions).

## [Unreleased]

## [0.1.0] - 2026-12-23

The first public version. It was called `prod-flow` before.

### Added

- The flow in nine stages: explore, refine, plan, implement, proof, review, fix, audit, pull request. Run all of it, one stage, or any mix.
- Gates that a script checks, so the agent cannot just say that something is done.
- Reviews by Claude, Codex and Gemini in a throwaway copy of the code.
- `greenfield`: an interview that turns an idea into flows and user stories.
- `migration`: an inventory of an old project, its hidden rules and bugs with proof, and a spec for each feature.
- Start from a Jira, Linear or GitHub ticket. Export stories and specs to all three.
- GitHub and GitLab flavors.
- Advice by version, and 54 antipattern checks, for TypeScript, Vue, Nuxt, Python, Django, Dart and Flutter.
- `flow version` prints the installed version.

### Changed for people who used `prod-flow`

- The command is now `triplepstack`. `greenfield` and `migration` are part of it.
- Settings live in `~/.triplepstack/` and `.triplepstack/`. The installer moves the first one. Rename `.prod-flow/` inside your projects yourself.

### Not tested yet

- Live reviews by the three providers, opening a real pull request, and creating real tickets in Jira and Linear.
- The Dart and Flutter advice comes from the official docs and source code. No Dart or Flutter tool was run.

[Unreleased]: https://github.com/tripleP16/triplepstack/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/tripleP16/triplepstack/releases/tag/v0.1.0
