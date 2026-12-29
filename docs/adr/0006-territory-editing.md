# ADR 0006: Sectors are trimmed and archived

Status: accepted

## Context
An incident belongs to the sector where it was reported. That only works if sectors do not overlap, and past records must keep making sense when the territory is reorganized.

## Decision
- A new boundary gives way to the sectors already there. The server cuts the overlap and names the neighbours, so nobody has to trace a shared border by hand. A boundary that crosses itself is refused.
- Sectors are archived, never deleted. Incidents, vehicles and shifts keep the one they had, and new incidents ignore it. A recovered sector is trimmed again, since its place may have been taken.
- Changing a boundary does not reassign past incidents.
- Places are deleted, because no record refers to them.

## Consequences
- To move a border between two neighbours, first shrink one and then extend the other.
- The editor handles sectors of one piece. Those with several parts or holes can be renamed, archived or drawn again.
- Visitors of the public demo can edit its territory. The periodic reset restores it.
