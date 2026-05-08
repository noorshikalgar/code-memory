Now improve the code-memory prototype.

Add:
1. A context budget system:
   - --max-lines
   - --max-chunks
   - prefer symbols and summaries first
   - only include raw code chunks when highly relevant

2. Add a memory update flow:
   - after a task, user can run:
     code-memory remember --task "<task>" --files "file1,file2" --note "<what changed>"
   - update current-task.md, decisions.md, and affected file summaries

3. Add better retrieval scoring:
   - exact filename match
   - symbol name match
   - folder/path match
   - keyword match
   - summary match

4. Add a command:
   code-memory context "<task>" --format markdown

This should print a clean context pack that can be pasted directly into Qwen 9B, Codex, Claude, or any local coding model.