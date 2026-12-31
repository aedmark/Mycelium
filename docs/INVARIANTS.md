# Mycelium invariants

## INV-001 Core dependency direction

**Contract.** Fruiting bodies may import the core. The core must remain independent of Lichen, Muscaria, and Spore. [Maintainer rules](../AGENTS.md)

## INV-002 Local database files

**Contract.** Keep local SQLite data out of Git. [Maintainer rules](../AGENTS.md) · [Ignore patterns](../.gitignore)

## INV-003 Core schema authority

**Contract.** Confirm changes to the `PhysicsPacket` or `HalcyonStore` schemas with the maintainer. Halcyon schema changes must be backward-compatible. [Maintainer rules](../AGENTS.md)

## INV-004 Core Chat retention and credential intake

**Contract.** Keep completed conversations and vitals recoverable across server restarts. A new chat preserves the earlier conversation for reopening. Reject messages with detected credentials before model generation. Muscaria, Spore and Lichen reject them too, each with allowances for its own work ([boundaries](SECURITY.md)). [Retention decision](DECISIONS.md#q-001-conversation-retention-and-credential-handling-2026-11-26-decided-for-p4-03)
