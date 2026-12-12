# Plugins

A plugin is a folder with `helpers.py`, `SKILL.md`, or both:

- `helpers.py`: public functions become `draco.<folder>.<fn>` in Blender scripts. Import the built-in helpers with
  `from . import mat, mesh`. Give each function a one-line docstring: `search` indexes the first line.
- `SKILL.md`: a playbook with `name` and `description` frontmatter. Mention your helpers as `draco.<folder>.<fn>`
  so the knowledge graph links them.

Install: copy the folder to `~/.draco-blender-mcp/plugins/`, or point `DRACO_BLENDER_PLUGINS` at the folder that
holds it (several paths separated by `:` on macOS/Linux, `;` on Windows). Set the variable for both the MCP server
and Blender. Restart both, or run `draco.load_plugins()` in Blender. Folder names are lower case, and can't reuse a
built-in module name such as `mesh`.

`stairs/` is a working sample.

Licences: a plugin can use any licence you like, but don't paste GPL code (most Blender addons, and MCP for Blender
2.4.0 or later) into this MIT repo. Calling an installed addon's operators from a plugin is fine.
