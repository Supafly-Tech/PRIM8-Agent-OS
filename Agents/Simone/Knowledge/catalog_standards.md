# Simone Catalog Standards
- Primary active Drive catalog sheet: `PRIM8 3.0 — Simplified Song Catalog (Working Copy)`.
- Legacy `Song Catalog (Skydive)` is historical reference only.
- Target authoritative database: Supabase (read-only audit found schema/RLS gaps on Dec 28, 2026 — **no live writes enabled**).
- Stable IDs: `CAT-###` immutable keys. Never reuse removed IDs (`CAT-007`, `CAT-012`).
- Unknown identifiers (`ISRC`, `UPC`, release date) stay blank / `NEEDS_VERIFICATION` — never invented.
