# Third-party notices

Legal attribution. Do not load this file into a prompt.

This skill paraphrases engineering principles from
[poteto/noodle](https://github.com/poteto/noodle) at commit
`82d2921c52370f23f29086de81ccfb600939c037` (`82d2921`) and from
[poteto/brainmaxxing](https://github.com/poteto/brainmaxxing) at commit
`ec4d8e43dee639d6f5d94aed3ca16af7b298ecfc` (`ec4d8e4`), which packages the
same principles for other projects. One review question comes from
[poteto/how](https://github.com/poteto/how) at commit
`b1ef42969ea7a2bb50aa26c2480274828a0385e7` (`b1ef429`). It is not a fork and
does not vendor their source. Prose is paraphrased. The script is new.

## Studied upstream paths

`poteto/noodle` (`82d2921`):

- `CLAUDE.md`
- `brain/principles/migrate-callers-then-delete-legacy-apis.md`
- `brain/principles/redesign-from-first-principles.md`
- `brain/principles/outcome-oriented-execution.md`
- `brain/principles/subtract-before-you-add.md`
- `brain/principles/encode-lessons-in-structure.md`
- `.agents/skills/execute/SKILL.md`
- `.agents/skills/plan/SKILL.md` and `.agents/skills/plan/references/templates.md`
- `.agents/skills/quality/SKILL.md`
- `brain/archive/plans/28-rename-prioritize-to-schedule/overview.md`
- `brain/archive/plans/39-charmbracelet-v2-upgrade/overview.md`
- `brain/archive/plans/47-delete-go-tui/overview.md`
- `brain/archive/plans/72-go-structural-cleanup/overview.md`
- `brain/archive/plans/74-vestigial-queue-cleanup/overview.md`
- `brain/archive/plans/112-codebase-simplification-audit/overview.md`
- `brain/plans/115-canonical-state-convergence/overview.md`

`poteto/how` (`b1ef429`):

- `skills/how/references/critique-rubric.md` ("Are there legacy paths being
  preserved for compatibility that no one depends on?", the Evolution
  Readiness lens). The question is adapted in the `pr-review` skill.

## MIT License (poteto/noodle, poteto/brainmaxxing, poteto/how)

MIT License

Copyright (c) 2026 Lauren Tan

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
