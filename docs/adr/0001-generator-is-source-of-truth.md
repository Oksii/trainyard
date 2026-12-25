# The generator is the map's only source of truth

The map is written as code: a generator emits the `.map` that q3map2 compiles, and the `.map` is a build output, never edited and committed by hand. When someone shapes the map in NetRadiant between phases, the change comes back as notes (a screenshot, a `/viewpos`) or as an edited `.map` that is diffed and ported into the generator; the edited file itself is thrown away.

We chose this over hand-editing in Radiant because the map is built by an agent that can change and diff source but cannot work an editor's viewport, and because the layout is meant to move between betas: a generator rebuilds every route, spawn and trigger consistently from one change, where hand edits drift and cannot be re-derived. The cost is that a Radiant edit takes a round trip instead of landing directly, and that detail work in Dressing must also be expressed in the generator.
