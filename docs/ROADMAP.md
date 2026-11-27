# Writer World — Initial Roadmap

This is a planning document, not a promise of release dates. Priorities should be revised after the latest source is imported and audited.

## Phase 0 — Establish a reliable baseline
- [ ] Import the latest source code into the repository.
- [ ] Confirm the current version and application entry point.
- [ ] Add a suitable .gitignore.
- [ ] Document installation, development setup, and packaging.
- [ ] Establish a repeatable test/build procedure.
- [ ] Confirm project save, reopen, backup, and recovery behavior.

## Phase 1 — Stabilize existing workflows
- [ ] Fix and test Delete-key behavior on the Board.
- [ ] Clarify and implement the intended paragraph indentation behavior on Enter.
- [ ] Investigate duplicate image rendering in cards.
- [ ] Diagnose the pink appearance of the light theme.
- [ ] Verify the startup screen simplification.
- [ ] Add a separate display-name field when creating hyperlinks.

## Phase 2 — Improve World and Board
- [ ] Add Create object to category context menus in World.
- [ ] Improve board selection and keyboard interaction.
- [ ] Ensure deletion does not trigger while the user is editing text.
- [ ] Verify card relationships and persistence.

## Phase 3 — Improve Map
- [ ] Add connections between map markers.
- [ ] Let users choose connection colors.
- [ ] Add a connection name.
- [ ] Allow an optional link from a connection to a World entity.
- [ ] Add useful marker hover information.
- [ ] Add a Show all names toggle.
- [ ] Verify saving and reopening maps with all connection metadata.

## Phase 4 — Prepare a public release
- [ ] Create onboarding and a sample project.
- [ ] Add reliable export and backup guidance.
- [ ] Test the packaged Windows build on a clean environment.
- [ ] Prepare screenshots and a demonstration video.
- [ ] Finalize license, purchase/update policy, and support policy.
- [ ] Decide whether the first public release should be Early Access or 1.0.

## Definition of done

A feature is not complete merely because it works once in the development environment. It should be tested for:
- normal use;
- edge cases and keyboard focus;
- save/reopen persistence;
- failure and recovery behavior;
- packaged Windows build behavior.
