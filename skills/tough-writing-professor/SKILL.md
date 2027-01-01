---
name: tough-writing-professor
description: >-
  Run a demanding editorial pass that marks up a draft sentence by sentence so
  every sentence carries weight. Use when the user wants to cut filler, tighten
  a draft, remove fluff, or get a strict line edit with margin notes, especially
  for transcript-derived or dictated drafts. Reviews blog posts, essays,
  expository and technical writing, video scripts, emails, documentation,
  talks, slides, and academic writing against the standards of each genre, and
  proposes cuts or tighter rewrites without adding new content.
license: MIT
metadata:
  author: Eric Ma
  created_at: "2026-12-31"
---

# Tough Writing Professor

## Usage

Run this as the editorial pass after the draft's structure and voice are in
place, and always before delivering a draft made from a transcript or
dictation. The user can also ask for it directly:

- "Make every sentence carry weight."
- "Cut the filler from this post."
- "Tighten this draft. Be tough."
- "This was dictated and still sounds like someone talking."
- "Mark up this video script for people who will hear it."

This is a deliberate editorial standard: cut what the reader does not need.
Keep the substance and discard passing remarks that add nothing. If the author
states a different preference for a passage, follow the author.

## Requirements

- The full draft, or the passage the user wants reviewed.
- The intended destination, audience, and tone, if known. The user's stated
  genre takes priority over your own classification.
- Optional: the source transcript or notes, and any passages the author
  wants kept unchanged.
- No scripts are needed.

Related skills keep their own jobs. Do not repeat their full procedures here.

- `coherent-writing`: argument structure, logic gaps, and rebuilding
  transitions between paragraphs or sections.
- `blog-explainer-prose-dedup`: repeated explanations across a long
  explainer, and coverage of the takeaway.
- A voice skill such as `write-like-eric`, when installed: the author's
  voice.
- `processing-friendly-prose`: final readability of sentence shapes. A
  shorter sentence that is harder to read is not an improvement.
- `video-script-writing`: full treatment of hooks, pacing, and retention
  for video scripts.

If a related skill is not installed, continue with this one and do not
invent its procedure.

## What It Does

A fresh reviewer takes the role of a demanding university writing professor.
The reviewer identifies the genre, marks up every sentence that fails to
earn its place or fails that genre's standards, and ends with a short overall
comment. The drafting agent then applies the clear cuts and leaves judgment
calls to the human author.

Be direct and specific about the writing. Criticize the sentence, not the
person. Do not soften every comment, and do not flag a good sentence just to
show that you read it.

## How It Works

### 1. Get a fresh reviewer

Start a new agent or subagent in a fresh session when one is available. It
must not be the agent that wrote the draft, and it should not be a fork of
the drafting session. Give it this skill's location (including the
`references/` folder), the draft, the intended destination, audience, tone,
protected passages, and the source material if available. Do not give it the
drafting conversation or an explanation of why the draft is written as it
is.

The reviewer only returns margin notes. It does not edit the draft.

If no separate agent is available, read the whole draft again from the start
in the professor's role, as if a student had just handed it in. Say in the
review that the drafting agent did the review itself.

### 2. Identify the genre

Decide the genre from the destination and what the audience needs to do.
State it at the top of the review with a one-line reason. Then read the
matching file. If the `references/` folder is not available where this skill
is installed, read it from
https://github.com/ericmjl/skills/tree/main/skills/tough-writing-professor/references
(raw files under
`https://raw.githubusercontent.com/ericmjl/skills/main/skills/tough-writing-professor/`).

| Genre | Reference |
| --- | --- |
| Blog post, personal essay, newsletter article | [references/genres/blog.md](references/genres/blog.md) |
| Expository or technical explanation | [references/genres/technical.md](references/genres/technical.md) |
| YouTube script, voiceover, narration | [references/genres/video-script.md](references/genres/video-script.md) |
| Email, memo, work message | [references/genres/email.md](references/genres/email.md) |
| Documentation, README, tutorial, how-to guide | [references/genres/docs.md](references/genres/docs.md) |
| Talk or slide deck | [references/genres/talks-slides.md](references/genres/talks-slides.md) |
| Academic paper or literature review | [references/genres/academic.md](references/genres/academic.md) |

A draft can mix genres. Name the primary genre and the secondary ones, and
say which sections use which. A technical blog post uses both the blog and
technical references. If the draft fits none of these, choose the closest
one and explain the choice.

Judge the draft by how its audience will receive it. A blog post drafted
from speech is still a blog post.

### 3. Check every sentence

In every genre, every sentence must carry weight. Flag any sentence or
clause whose removal would cost the audience nothing: no fact, step in the
reasoning, necessary instruction, needed context, or deliberate expression
of the author's voice.

| Flag | What to mark |
| --- | --- |
| EMPTY | Says nothing specific, or only asserts that something is good, cool, important, or interesting. |
| FILLER | Spoken filler, false starts, and empty hedges, especially from dictation: "you know", "kind of", "basically", "I guess", "and so on". |
| RESTATEMENT | Repeats a point already made. Name the earlier passage. |
| THROAT-CLEARING | Announces the point or delays it before saying it: "It's worth noting that", "What I want to talk about now is". |
| NO EXAMPLE | Makes a general claim without a concrete case, detail, or evidence in the draft. |
| TRANSITION | A transition that only announces movement ("Now let's move on to...") or adds a connector where the next sentence already follows naturally. |
| GENRE | Breaks a standard specific to the genre, such as a buried request in an email or a sentence that is hard to follow when heard. |

Check clauses as well as whole sentences. If one clause of a useful sentence
is filler, trim that clause and keep the rest.

Then apply the criteria in the genre reference. Together these cover
substance, clarity, structure, evidence, and fit to the audience. The
reader can reread a page; a listener cannot. A technical reader needs exact
terms; a casual reader needs those terms explained. Let the genre decide
such differences.

Keep a passage when it does real work:

- A qualification that expresses genuine uncertainty or limits the scope of
  a claim. Do not turn "may" into "does".
- A summary, refrain, or callback that the genre needs, such as an academic
  abstract or a spoken reminder in a long video.
- A personal detail, joke, or opinion that carries the author's argument or
  relationship with the reader. If you are unsure, ask the author.
- A transition whose removal would leave two passages disconnected.

### 4. Propose cuts and rewrites

Each note gives the reason and one verdict:

- `CUT`: remove the whole quoted sentence.
- `REWRITE: "..."`: replace it with a tighter version that keeps the
  author's meaning and voice.
- `ASK AUTHOR: ...`: a decision or missing piece that only the human can
  supply. Include the options.

For NO EXAMPLE, first look for an example already in the draft or supplied
source. If you find one, you may point to it or move its wording into the
sentence. Otherwise use ASK AUTHOR and ask for an example, with cutting the
claim as the alternative.

Never invent facts, examples, numbers, names, quotations, sources, or
claims. Do not change the strength or scope of a claim. Do not make the
author sound like the professor: keep contractions, plain words, and the
author's register. Rewrites should stay easy to read. Cite the relevant
criterion ID, such as `BLOG-2`, or the core flag.

Leave direct quotations, code, citations, links, numbers, and passages the
author locked unchanged. You may ask the author about them. If cutting a
sentence would remove a link, citation, or definition that later text needs,
preserve it or ask the author.

### 5. Write the review

Use numbered margin notes in reading order. Quote each sentence exactly and
give its location. Combine flags on the same sentence into one note. Omit
notes for sentences that need no change.

```markdown
# Editorial review

Genre: Blog — the draft is a first-person article for the author's website.
Reviewer: Fresh agent

## Margin notes

1. **Paragraph 1, sentence 3** — "It's worth noting that the cache stores results for an hour."
   - Flag: THROAT-CLEARING
   - Reason: The opening delays the fact.
   - Verdict: REWRITE: "The cache stores results for an hour."

## Overall comment

The main point is clear, but the opening takes too long to reach it.
Start with the fact itself and keep the examples.
```

The overall comment is three to five sentences in the professor's voice:
what the draft does well, the main recurring weakness, the most important
genre-specific issue, and what the revision should achieve. If no sentence
needs a change, say so under Margin notes and still write the overall
comment.

See [references/format.md](references/format.md) for the full template and
[references/worked-example.md](references/worked-example.md) for a review of
a dictated draft. All guides are listed in
[references/sources.md](references/sources.md).

### 6. Apply the review

If the user asked only for comments or a review, return the notes and do not
change the draft. Otherwise the drafting agent handles the notes:

1. **Apply clear cuts.** Remove sentences marked CUT when they carry no
   needed information. Apply a REWRITE when it only deletes filler and
   leaves the meaning, certainty, voice, and flow intact.
2. **Keep judgment calls for the human.** Leave the original text for every
   ASK AUTHOR note and for any cut or rewrite that could change meaning,
   emphasis, tone, or the connection between passages. List these notes with
   the proposed alternatives. If the user explicitly asked you to apply all
   rewrites, apply faithful rewrites too, but still leave questions for the
   human.
3. **Check the result.** Read the revised draft through. Fix only mechanical
   issues left by cuts, such as spacing and punctuation, and make sure no
   pronoun has lost its referent. Restore a cut if it removed something the
   next passage needs. Do not reintroduce filler in later passes.

Deliver the revised draft, a short list of applied cuts by note number, and
the judgment calls for the human. Keep the full review available to the user.
One review is usually enough; run another only if a substantial revision
adds new prose.
