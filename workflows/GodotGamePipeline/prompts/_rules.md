# Rules (append to every prompt)

- Use only the tools, nodes, models and engines already installed in this repository's organised folder (`tools/godot/`, `tools/godot-mcp-pro/`, `venv/`, `comfyui/`, Blender). Do not install or download anything, do not restart ComfyUI or Godot, do not kill processes, do not edit custom-node code and do not change temp paths.
- ComfyUI runs on port 8188. Queue one job at a time and wait for it to finish.
- Only write inside the project root (`{{PROJECT}}`). Do not modify the repository's source files; create new files inside the project instead.
- Prefer the Godot MCP tools (the `godot-mcp-pro` server configured for this project) for editor, scene, script, playtest, input, screenshot and runtime inspection. The optional `godot-cli` command-line wrapper is a fallback only.
- If something blocks you, stop and tell the user what and why. Do not work around a missing tool or model.
- Measure, don't guess: check sizes, triangle counts, positions, frame times and timings with real numbers.
- Look at every visual result yourself (renders or screenshots) before calling it done.
- Do not end your turn while a ComfyUI job, Blender or Godot process is still running. Wait for it and check the result.
- Finish with a short summary: what you did, where the files are, what failed, and what is still a placeholder.
