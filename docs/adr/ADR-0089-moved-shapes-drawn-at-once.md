# ADR-0089: Draw moved shapes at once and update the 3D scene in place

- Status: Accepted
- Date: 2026-12-30
- Extends: ADR-0051 (shape previews), ADR-0050 (real-time edits)
- Supersedes: ADR-0051 (in part: mesh shapes have a preview too), ADR-0053 (in part: the
  same)

## Context
Builders want to place and change shapes as directly as in Blender or Unity. Measured on a
20-gore design with two antennas and two mesh eye pods (5,737 vertices each):

- Every change rebuilt the whole main 3D view: the envelope was tessellated, coloured and
  uploaded again although only a shape had moved, about 0.4 s in the GUI thread, several
  times per edit.
- A mesh shape had no preview, so a nudged eye pod stayed where it was until it was placed
  in full, about 2.4 s later.
- Dragging a shape moved a ring (3D view) or a ball (*On the balloon*), not the shape.

## Decision
- **A moved shape is moved, not computed.** `project.shapes.display_motion` gives the rigid
  motion from the base frame a shape was last placed in to the one of its new placement.
  The views draw the last skin carried by it from the moment the placement changes. While
  a shape is dragged, only its actors' matrices change (`drag_motion`), and those of the
  shapes mirrored with it (`project.symmetry.linked_placements`).
- **Mesh shapes have a preview**: `preview_primitive` clips the mesh and cuts its panels
  exactly as the placement does, and skips only the flattening. The drawn skin is the
  placed one, bit for bit.
- **The scene is updated in place.** The 3D view keeps what every actor was drawn from and
  touches only those whose content changed. The envelope's own layers are built again only
  when something they are drawn from changes. With the section plane, the profile spline
  or a result's colour scale shown, the scene is still rebuilt from scratch.
- **The picture comes first.** The shape service announces an edit before it starts its
  workers, so the first frame does not compete with them for the interpreter.

## Consequences
- The moved skin is exact for a move round the envelope (it is a surface of revolution).
  For a move up the tape or a new lean its edge can stand off or dip into the envelope
  until the preview arrives (about 0.1 s to 0.3 s of computing per shape).
- It is a drawing aid, as the previews are: the status still says *updating…*, and checks,
  pieces, simulations and exports use only the full placement. No numerical result, file
  format or build-pack file changes.
- The other shapes of a moved *group* follow when the drag ends, not during it.
- The full placement of a mesh shape takes as long as before; it only no longer holds up
  the picture.
