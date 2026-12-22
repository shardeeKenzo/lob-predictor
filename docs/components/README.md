# Component design docs

One file per component. Each explains what the component does, how it works, and every decision made
about it: the choice, the reasoning, and the rejected alternatives. These docs are the source of truth;
read the relevant one before working on a component, and update it in the same step as any decision or
code change.

## Format of a component doc
1. **Status / Phase:** where it stands.
2. **Purpose:** why it exists.
3. **How it works:** the current design, kept in sync with the code.
4. **Files:** each file, its status (proposed / approved / implemented) and role.
5. **Decisions:** numbered `D1, D2, …`, never renumbered. Each has date, choice, why, rejected
   alternatives. If a decision is reversed, mark it *Superseded by Dn* instead of deleting it.
6. **Verified external facts:** API limits, payload fields, library behaviour, each with the date checked.

## Components

| Component | Doc | Phase | Status |
|---|---|---|---|
| Recorder | [recorder.md](recorder.md) | 1 | In progress |
