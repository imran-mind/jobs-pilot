# JobPilot

A personal AI job-finding agent. Upload your resume and LinkedIn PDF once; every morning get one email with the few jobs that genuinely fit, why they fit, and a tailored resume for each.

> Status: pre-development. Design docs and backlog are ready; code is built story by story from GitHub issues.

## Monorepo

| Path | What |
|---|---|
| `frontend/` | Next.js + TypeScript web app |
| `backend/` | FastAPI API, LangChain/LangGraph agents, scheduler worker |
| `docs/` | Product vision, architecture, data model, API, agents, testing, conventions, UI guidelines |
| `CLAUDE.md` | Instructions for Claude Code (start here) |

## Building with Claude Code

1. Open the repo in Claude Code. It reads `CLAUDE.md` automatically.
2. Pick the next open story in the backlog (GitHub issues labelled `type:story`, in dependency order; see `docs/backlog.md`).
3. Run `/implement-story <issue-number>`.

## Local setup (once scaffolded)

Requirements: Docker, Python 3.13 + `uv`, Node.js 24+ + `pnpm`.

```bash
cp backend/.env.example backend/.env       # add keys, or set FAKE_LLM=1 to run offline
cp frontend/.env.example frontend/.env.local
make up      # MongoDB Atlas Local + Mailpit (http://localhost:8025)
make dev     # api :8000, worker, web :3000
```
