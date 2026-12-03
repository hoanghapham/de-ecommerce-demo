---
schema_version: docs_agent.doc.v1
slug: policies
kind: policy
status: active
durability: durable
---

# Autonomy Policy

This policy defines when agents may proceed, shape work, or ask the user before implementing anything in this project.


## Proceed Autonomously

Agents may proceed without clarification when all of these are true:

- The item is Ready or otherwise explicitly in scope.
- The user says approval is not required.
- The work is low-risk, reversible, and within existing conventions.
- Acceptance criteria are clear.
- No production behavior, public interface, schema, governance, dependency, external-service, security, or privacy boundary changes.


Examples:

- Update documentation for behavior already implemented and verified.
- Add focused regression tests for existing behavior.
- Make an internal-only refactor that preserves pipeline behavior.


## Must Ask Before Implementation

Agents must ask the user before implementation when work:

- Changes pipeline schedules, task behavior, retries, alerts, budgets, or production data flow.
- Changes public CLI behavior or command surfaces.
- Changes artifact schemas.
- Changes governance, autonomy, or committed-vs-ignored artifact policy.
- Changes security/privacy posture.
- Introduces dependencies or external services.
- Promotes KIV into active scope.
- Is irreversible or hard to revert.
- Has multiple valid product interpretations.
- Has insufficient evidence or confidence to proceed safely.


## Approval Checkpoints

Agents must stop:

- After implementing each phase in any plans
- Before changing schemas, public interfaces, production behavior, or durable governance policy.
- Before crossing a destructive, irreversible, billed-API, or external-service boundary.
- Before marking work Done when acceptance criteria changed during implementation.
- When confidence or evidence is insufficient for the next implementation step.


## Policy Precedence

When instructions conflict, resolve them in this order:

1. System/developer instructions.
2. Explicit current user instruction or approval.
3. Repo `AGENTS.md`.
4. `docs/docs_agent/policies.md`.
5. `docs/plan.md`.
