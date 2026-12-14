# DRAFT: add to AI PROJECTS only AFTER you run it and push it to GitHub

**FNOL Agent: Health Insurance Claim Intimation on WhatsApp** | github.com/onurag07/fnol-agent

Tech: Python, FastAPI, LangGraph, Amazon Bedrock, WhatsApp Cloud API, SQLite, Docker, pytest

- Built a conversational agent that takes a hospital-admission claim intimation over WhatsApp or chat, asks for missing details one step at a time, and creates a claim ticket for the claims team.
- Used the LLM only to read the user's message into fields. Code validates every field, checks identity (registered mobile) and decides the next step, and every reply comes from a fixed template, so the agent cannot promise coverage or invent facts.
- Added rules for late intimation, network-hospital check and priority, and hand-off to a human for complaints, failed verification, inactive policies and suspicious input.
- Secured the WhatsApp webhook with signature checks and duplicate-message protection, and kept sessions in SQLite. Audit logs hold hashes and field names, never message text or phone numbers.
- Wrote pytest tests, including a model that returns invalid or malicious output, to show the agent rejects it.
- [Keep ONLY if true] Deployed the Dockerized service on AWS EC2 from ECR, with Bedrock for language understanding.

## Before you add it
- Keep a bullet only after you have run it yourself. Read the code once: an interviewer will ask why code decides and templates reply.
- The WhatsApp bullet is true only after you connect a real Meta test number. Without that, say "webhook adapter with signature checks" instead.
- Skills section: add "WhatsApp Cloud API" only after the connection works. Add numbers only from your own eval run.
