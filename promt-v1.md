Build a local coding-memory CLI for small local LLM workflows.

Goal:
Create a working prototype named code-memory that helps small models work on coding projects without loading the whole repo into context.

Core idea:
The tool scans a project, builds a project map, symbol index, file summaries, and chunk index. It stores memory locally in .code-memory/. The LLM can later retrieve only relevant files/chunks for a task.

Use Python.

Requirements:
1. CLI commands:
   - code-memory init
   - code-memory scan <project_path>
   - code-memory ask "<task>"
   - code-memory read <file_path>
   - code-memory update-summary <file_path>
   - code-memory status

2. Local storage:
   .code-memory/
     project-map.md
     current-task.md
     decisions.md
     file-index.json
     symbol-index.json
     chunk-index.json
     summaries/
     chunks/

3. Scanner:
   - ignore node_modules, .git, dist, build, .next, .venv
   - support .ts, .tsx, .js, .jsx, .py, .md, .json
   - split large files into chunks
   - store chunk path, original file path, start line, end line
   - generate basic file summaries without using an LLM first

4. Symbol index:
   - detect functions, classes, exports, React components, Angular services/components/modules, Python defs/classes
   - store symbol name, type, file path, line number

5. Retrieval:
   - code-memory ask should not call an LLM yet
   - it should return a context pack:
     - task
     - relevant files
     - relevant symbols
     - relevant chunks
     - project map
   - use keyword scoring first
   - make it easy to later plug in embeddings

6. Testing:
   - create a small sample project inside tests/fixtures/sample-app
   - write tests for scan, chunking, symbol extraction, retrieval
   - use pytest

7. Output:
   - clean project structure
   - README.md with usage examples
   - AGENTS.md explaining how Codex/local LLM should use this tool
   - make sure commands work from terminal

Important:
Keep it simple but production-shaped. Do not over-engineer with vector DB yet. Use JSON and Markdown files first. Make the first version reliable, testable, and easy to extend.