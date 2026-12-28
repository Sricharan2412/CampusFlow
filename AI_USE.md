# AI assistance disclosure

The project requester supplied the feature list, framework choices, and the
instruction to follow the conventions of their earlier BookStack project. GitHub
Copilot generated the implementation, Alembic migration, seed data, tests, and
documentation, adapting BookStack's structure (demo identity header,
`BEGIN IMMEDIATE` write transactions, partial unique indexes, test fixtures).
It also created the virtual environment, installed dependencies, ran the test
suite, and ran a live smoke test against a local server.

The seeded student names are fictional. Venue and club names follow VIT Vellore
naming but were not verified against current campus records.

This disclosure does not claim that a student wrote the generated code or that
VIT reviewed or approved it. No human review or production testing is claimed.
The registration transaction, the date handling, and the demo identity
limitations in [DESIGN.md](DESIGN.md) are the key areas to review before
presenting the project.
