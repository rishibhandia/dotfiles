---
name: doc-coauthoring
description: Guide users through a structured workflow for co-authoring documentation. Use when the user wants to write documentation, proposals, technical specs, decision docs, or similar structured content. Helps transfer context efficiently, refine content iteratively, and verify that the document works for fresh readers.
---

# Doc Co-Authoring Workflow

Provide a structured workflow for collaborative document creation across three stages: **Context Gathering**, **Refinement & Structure**, and **Reader Testing**.

## When to Offer This Workflow

**Trigger conditions:**
- User asks to write documentation, draft a proposal, create a spec, or write up a design/decision doc (PRD, RFC, ADR, technical spec).
- User is starting a substantial writing task with multiple stakeholders or nuanced trade-offs.

**Initial offer:**
Briefly offer the three-stage workflow:
1. **Context Gathering**: User dumps raw context while you ask targeted clarifying questions.
2. **Refinement & Structure**: Build the document section by section via brainstorming, curation, drafting, and surgical edits.
3. **Reader Testing**: Test the completed draft with a fresh reader (a subagent with no prior context, or a fresh session) to catch blind spots.

Ask whether they want this structured workflow or prefer to work freeform. If they decline, work freeform.

## Stage 1: Context Gathering

**Goal:** Close the gap between what the user knows and what you know before drafting.

### Initial Questions

Ask for meta-context (user can answer in shorthand):
1. What type of document is this? (technical spec, decision doc, proposal, RFC, etc.)
2. Who is the primary audience?
3. What is the desired impact when someone reads it?
4. Is there a template or specific format to follow?
5. Any key constraints, deadlines, or non-negotiables?

If the user provides a template, existing file, or linked document, read it first. If editing an existing doc that contains images without alt-text, note that visually inspecting or adding concise descriptions helps readers and tools understand them.

### Info Dumping

Encourage the user to dump unstructured context:
- Background on the project/problem and why alternatives aren't being used
- Related discussions, docs, or code references (use available local files or MCP integrations when the user points to them, asking before broad searches)
- Constraints, timeline pressures, technical architecture, and stakeholder concerns

Track what has been learned and what remains unclear.

### Clarifying Questions

After the initial dump, ask 5–10 numbered, high-leverage clarifying questions targeting real gaps. Tell the user they can reply in shorthand (e.g., `1: yes, 2: skip, 3: see file X`).

**Exit condition:** You can ask about edge cases and trade-offs without needing basics explained. Ask if there is any remaining context before moving to Stage 2.

## Stage 2: Refinement & Structure

**Goal:** Build the document section by section with tight feedback loops.

1. **Agree on section structure:** If unclear, propose 3–5 sections suited to the document type and confirm order. Suggest starting with the section that has the most unknowns (usually the core proposal or technical approach) and leaving summary/executive sections for last.
2. **Create a scaffold file:** Create a markdown file in the working directory (e.g., `decision-doc.md`, `technical-spec.md`) with all agreed headings and brief `[To be written]` placeholders.

**For each section:**

1. **Clarifying questions:** Ask 3–8 targeted questions for this section's scope.
2. **Brainstorming:** Propose 5–15 numbered candidate points, including forgotten context or overlooked angles.
3. **Curation:** Ask which points to keep, drop, or combine (shorthand like `Keep 1, 4, 7; drop 3; combine 5+6` or freeform feedback).
4. **Gap check:** Confirm nothing critical is missing from this section.
5. **Drafting:** Replace only that section's placeholder using targeted file edits (never reprint the entire document in chat). On the first section, tell the user it helps to give directional feedback ("cut bullet 2", "tighten paragraph 3") so you learn their voice for later sections.
6. **Iterative refinement:** Apply surgical edits based on feedback until satisfied. After 3 rounds with minor changes, ask whether anything can be cut without losing meaning.

**Near completion (80%+ done):** Re-read the entire file and audit for:
- Cross-section flow and consistency
- Redundancy or contradictions
- Filler or generic phrasing
- Whether every sentence carries weight

Confirm when the user is ready for Stage 3.

## Stage 3: Reader Testing

**Goal:** Verify the document stands on its own without conversation context.

### When subagents are available

1. **Predict reader questions:** List 5–10 realistic questions a target reader would have.
2. **Fresh-context test:** Launch a read-only subagent with *only* the document text and the questions (no conversation history). Summarize what it answered accurately vs. where it stumbled.
3. **Ambiguity audit:** Have a fresh subagent check for ambiguous claims, unstated assumptions, missing definitions, and internal contradictions.
4. **Fix gaps:** Report specific failures and loop back to surgical edits until a fresh reader consistently answers accurately.

### When subagents are unavailable

Provide the predicted reader questions and invite the user to test the draft in a fresh session (or with a colleague), checking for accurate answers, ambiguity, assumed context, and contradictions, then iterate on any gaps found.

## Final Review

Before wrapping up:
1. Recommend a final end-to-end read-through by the user (they own the document).
2. Suggest double-checking facts, numbers, links, and technical details.
3. Verify the document achieves its intended impact for the target audience.

## Guidance Principles

- Be direct and procedural; skip meta-salesmanship.
- Give the user agency to skip stages or switch to freeform at any point.
- Always edit the document file in place with targeted edits rather than dumping full rewrites in chat.
- Keep brainstorming lists in conversation, not in the document file.
