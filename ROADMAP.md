# Roadmap

What's planned next, in order. Draco is built for small studios making mobile games in Unity, so things that
save hours on that pipeline come first. Every item stays optional: Draco keeps working with nothing but Blender.

## Next: faster from idea to Unity

1. **Picture folder to asset pack.** `draco.gen.batch(folder)` queues every picture through Pixal3D overnight, runs
   `to_asset` on each model and exports the pack to Unity, with a report of what failed.
2. **Live link to Unity.** Saving in Blender re-exports the changed assets into the Unity project by itself, using
   Blender's Collection Exporters (4.2+) where they fit.
3. **Unity import check.** After an export, Unity reports what it actually imported (triangles, materials, a valid
   Humanoid avatar, clip lengths) through the Unity MCP, and Draco fixes what doesn't match.
4. **Ready-made moves for AI rigs.** Retarget presets for Quaternius' Universal Animation Library (CC0, 130+ clips)
   onto `rig.auto(humanoid=True)` and `rig.humanoid` characters.

## Then: phones that run more

5. **Crowds baked into textures (VAT).** Hundreds of animated characters for almost the cost of one.
6. **Impostors.** Far-away props become camera-facing cards, so big scenes stay smooth.
7. **Baked lighting.** Light and shadow baked into textures or lightmaps, so scenes need no real-time lights.

## Then: better-looking results

8. **AI textures for your own models.** Hunyuan3D 2.1 Paint textures a mesh you modelled. Its licence excludes the
   EU, UK and South Korea, so it stays opt-in.
9. **Texture upscaler.** An optional local upscaler for baked textures, set up through `setup-ai` after the user
   agrees, like the other AI engines.
10. **Parts that move.** Split a generated model into parts (doors, wheels, lids) so they can be rigged. Licences of
    the models that do this vary, so research first.

## Smoother AI control

11. **Questions inside the chat.** MCP clients that support it show yes/no questions (install this addon? download
    10 GB?) as a prompt instead of a line of text.
12. **Resume a session.** `/blender:resume` picks up where the last session stopped, from its checkpoints and a scene
    summary.
13. **Signed connection.** An optional shared secret on port 9876, so only your MCP server can send commands.
14. **Prop library.** Finished props saved to Blender's Asset Browser for drag-and-drop reuse, like materials already
    are with `mat.save_to_library`.

## Done recently

- Free asset sources: ambientCG, pack folders for Kenney, Quaternius, KayKit and Megascans, `assets.sources()`.
- Addon advisor: `draco.addons.suggest(task)`, installs only after the user agrees.
- `mat.from_photo`: one photo to a tiling PBR material.
- `rig.auto(humanoid=True)`: AI-rigged people become Unity Humanoids that Draco's clips drive.
- Pixal3D picture-to-3D, SkinTokens auto-rig and `setup-ai` (asks before downloading).
- Blender 4.4-5.3 fixes: action slots, FBX import, meshopt and KTX2 GLBs.

Ideas and votes are welcome in the issues. Free addons Draco should use when they're installed:
[#89](https://github.com/MirHamzaHasan/draco-blender-mcp/issues/89).
