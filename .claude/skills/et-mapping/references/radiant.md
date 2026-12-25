# NetRadiant Custom and hand editing

**No proven round trip exists here.** The map has been generated from the start, and no Radiant edit has been ported back. The q3map2 we compile with comes from NetRadiant Custom, and the editor is installed as `netradiant-custom`. What follows from [ADR 0001](../../../../docs/adr/0001-generator-is-source-of-truth.md):

- The generated `.map` is `build/NAME/maps/NAME.map`. It opens as a build output: copy it before saving, because the next build overwrites it. `.map` files are not in git.
- Good uses: looking at the brushwork, finding a leak with the `.lin` file beside the map, reading another map's or a prefab's source, sketching an idea.
- An edit comes back as notes (a `/viewpos`, a screenshot) or as an edited `.map` that is compared with the generated one and rewritten in the layout. The edited file is then thrown away. There is no tool for the comparison in `tools/`; the first time this is needed, agree with the user how to mark what they changed.

The editor needs a game set up as Enemy Territory with the install's path. For the entity definitions, stock shader sources and a full sample map (`goldrush.map`) see the SDK's entry in [et-mapping-resources.md](../../../../docs/et-mapping-resources.md). Its files help when reading or editing by hand. Our build takes its shaders from the paks.

A prefab or model from outside enters the map through the layout: prefab brushes are rewritten as layout code, and a model is a `misc_model` whose files and shaders ship in the pk3 and pass the asset check.
