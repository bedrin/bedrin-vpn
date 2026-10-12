# AGENTS.md — Engineering Principles

## Project goal

A simple, reliable, maintainable personal VPN infrastructure for two European VPS instances (Netcup and Cherry), primarily for family travel to Russia.

The VPN must support automatic split tunneling, reliable mobile connectivity, and access to selected services on the home network through Tailscale.

## Golden rule: Boring infrastructure

**Prefer simplicity, reliability, and standard tooling over sophistication.**

The owner must be able to return to this repository after six months, understand its architecture in 10 minutes, and safely update or repair the infrastructure without learning a custom framework.

Optimize for minimal ongoing maintenance, not maximum automation.

## Technology principles

- Prefer standard Ansible YAML, built-in modules, Jinja2 templates, systemd, and Docker Compose.
- Prefer declarative configuration over imperative scripts.
- Do not create custom Python modules, filters, validators, renderers, code generators, or configuration frameworks without explicit approval.
- Avoid custom Bash scripts when native Ansible modules can do the job.
- Use Ansible roles when they provide meaningful reuse, not merely to split files.
- Prefer straightforward duplication of a few lines over unnecessary abstraction.
- Keep dependencies minimal and use standard Linux facilities.
- Do not introduce Kubernetes, management panels, custom orchestration, or unnecessary services.
- Prefer existing, well-maintained tools over code we would have to maintain ourselves.

## Scope and safety

- Work in small, independently understandable increments.
- Implement only the current requested milestone.
- Do not anticipate future features by creating scaffolding for them.
- Keep the existing bedrin-asus project independent and unchanged unless explicitly requested.
- Never contact or modify production servers, DNS, GitHub, or the home network without explicit approval.
- Never risk SSH lockout. Preserve existing administrative access until independently verified.
- Do not print, commit, or expose credentials.
- Use SOPS + age when secret management is introduced, without creating a custom secret-management framework.

## Testing

- Use standard tools: ansible-lint, YAML validation, Ansible syntax checks, and native application configuration validators.
- Add tests for meaningful failure risks, not merely to increase test coverage.
- Avoid custom test harnesses for functionality already covered by standard tools.
- Distinguish static validation from actual network and application testing.
- Test one VPS before extending the implementation to the other.

## Change discipline

Before substantial implementation, briefly explain the approach and expected changes.

If a task appears to require a custom script, a new dependency, a large refactor, or more than roughly 10 changed files, explain why and ask for approval first.

After each task, report what changed, what was tested, what remains unverified, and how to roll back.

**A working, understandable 200-line solution is preferable to a 2,000-line platform with elaborate abstractions.**