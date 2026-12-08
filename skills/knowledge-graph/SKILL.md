---
name: knowledge-graph
description: "Design and build a knowledge graph as entities with cards and relationships with cards, using principles from published practice: scope the graph by the questions it must answer, decide what becomes an entity, an edge, or a card field, promote relationships that link more than two things, reuse stable identifiers and existing ontologies, resolve duplicate entities, record provenance on every edge, enforce the schema with validation checks, and version each build. Use when the user asks to 'build a knowledge graph', 'design a KG schema', 'model this domain as a graph', 'should this be a node or an edge?', 'where does this fact go?', 'how do I merge duplicate entities?', or to turn notes, papers, tables, or database records into entities and relationships. Includes biomedical examples, a build workflow, a validation script, and a review checklist."
license: MIT
---

# Knowledge graph

A knowledge graph stores what you know as things and the relationships between
them. This skill helps you decide which things become entities, which
connections become relationships, and where each piece of information goes. It
also collects the build practices that published knowledge graphs, standards,
and survey papers agree on, so the graph stays consistent and trustworthy as it
grows.

## Usage

Use this skill when you're designing a new knowledge graph, reviewing one that
already exists, or deciding how to represent one fact. Typical asks:

- "Build a knowledge graph from these papers."
- "Design a schema for a drug-target graph."
- "Should this be a node or an edge?"
- "Where does the dose go, on the drug or on the relationship?"
- "How do I merge duplicate entities?"
- "Turn these notes or tables into entities and relationships."

Before you start, settle three things with the user when they aren't already
clear:

- **The domain**: which part of the world the graph covers, such as drugs and
  their targets, people and organizations, or papers and authors.
- **The questions**: what people will ask the graph. The questions decide which
  things and relationships are worth modeling.
- **The sources**: where the facts come from, such as papers, databases, notes,
  or tables, and what license each one carries.

The modeling decisions are the same whether you store the graph in a graph
database, in RDF (the Resource Description Framework), or in plain JSON or
Markdown files.

## Requirements

- A source of facts, or a description of the domain.
- Agreement on the questions the graph should answer.
- Optional: `uv`, to run the bundled check in `scripts/check_graph.py` (see
  [Validate the graph](#validate-the-graph)).

## How it works

### Four modeling rules

1. **Nodes are things, and edges are relationships between two things.** "Nodes
   are nouns, edges are verbs" is only a first guess. Some edges aren't verbs
   (`part_of`, `located_in`, `subclass_of`, `has_dose`), a verb with more than
   two participants or properties of its own becomes a node, and literal values
   (numbers, dates, strings) usually go on a card as an attribute.
2. **Every entity has a card, and every relationship has a card.** An entity
   card holds identity: name, aliases, type, identifiers, definition, short
   description, and plain attributes. A relationship card holds the connection:
   evidence and sources, confidence, conditions, time range, and mechanism or
   direction. **The test:** if a fact mentions another thing that is (or should
   be) an entity, it's a relationship; if it's true of the entity on its own, it
   goes on the entity card. For example, "Imatinib is a small molecule, approved
   in 2001" goes on imatinib's entity card, while "Imatinib inhibits BCR-ABL"
   becomes the edge `imatinib --inhibits--> bcr-abl`.
3. **Promote a relationship to an entity** when it involves more than two
   things, or when other facts need to point at it. For example, "Trial T
   tested imatinib in chronic myeloid leukemia (CML) patients and improved
   survival" becomes a `trial-T` node linked to each participant.
4. **Generate lists of related things from the edges** instead of copying them
   onto entity cards by hand. For example, build `targets: [bcr-abl, kit,
   pdgfra]` from the `inhibits` edges that start at imatinib, and store each
   relationship in one direction.

[Modeling rules](references/modeling-rules.md) has the full rules, the imatinib
entity and relationship cards, and the promotion examples.

### Build workflow

Work through these steps in order. For a small graph, steps 1 to 4 fit on one
page; write them down anyway, because they become the schema.

1. **Write down the questions** and name who will use and maintain the graph
   ([scoping](references/scoping-and-questions.md)).
2. **Choose sources and identifiers.** For each source, check the license and
   record the version. For each entity type, pick the backbone vocabulary and
   its ID format ([identifiers](references/identifiers-and-entity-resolution.md)).
3. **List the entity types** and the fields on each entity card.
4. **List the relationship types** as a schema table: allowed subject and
   object types, direction, definition, card fields. Reuse existing names
   ([identifiers](references/identifiers-and-entity-resolution.md),
   [schema](references/schema-and-validation.md)).
5. **Classify each fact.** For every fact in the sources, apply the test from
   rule 2. If it's true of one entity on its own, put it on that entity's card.
   If it mentions another entity, make it a relationship.
6. **Check for promotion.** For each relationship, ask whether it links more
   than two things, or whether other facts need to point at it. If either is
   true, promote it to an entity (rule 3).
7. **Build a thin slice.** Ingest one source end to end, normalizing IDs as you
   go, and run the validation and the competency queries
   ([validation](references/schema-and-validation.md)).
8. **Resolve duplicates** as you add the next source
   ([entity resolution](references/identifiers-and-entity-resolution.md)).
9. **Record provenance** on every relationship card
   ([provenance](references/provenance-and-evidence.md)).
10. **Derive lists from the edges.** Find any list of related things that was
    written onto an entity card by hand, remove it, and generate it from the
    edges (rule 4).
11. **Spot-check** a sample of edges and merges against their sources, and
    record the error rate.
12. **Release.** Update the manifest and the changelog, label the version
    ([versioning](references/storage-versioning-and-size.md)), and then add the
    next source.

### Review checklist

Run through this list before you call a graph design done:

- [ ] Every node is a thing (or a literal value that the format requires to be
      a node), and every edge is a relationship between exactly two things.
- [ ] Every fact is on exactly one card: an entity card if it's true of one
      entity on its own, a relationship card if it mentions another entity.
- [ ] Entity cards carry identity: name, aliases, type, identifiers,
      definition, short description, and plain attributes.
- [ ] Relationship cards carry evidence and sources, and, where they apply,
      confidence, conditions, time range, and mechanism or direction.
- [ ] Every relationship that links more than two things, or that other facts
      point at, has been promoted to an entity.
- [ ] No entity card holds a handwritten list of related things; those lists
      are generated from edges, and each relationship is stored in one
      direction.
- [ ] No two entities stand for the same thing, and every merge is recorded
      with its method.
- [ ] Each question the graph is meant to answer is a test, and it passes.
- [ ] Every entity ID comes from a registered vocabulary or a documented local
      prefix, in one spelling, and no ID has changed meaning.
- [ ] Every relationship has a primary source and a method.
- [ ] Every relationship type is in the schema table with allowed endpoint
      types, a direction, and a definition.
- [ ] Validation runs on every build and fails the build on a violation.
- [ ] The build is scripted from versioned sources, with a manifest, licenses,
      and a changelog.
- [ ] No type or relationship exists that no question needs.

### Validate the graph

Run the bundled validator from the skill folder after each build. It checks
entity IDs, required card fields, edge endpoints and endpoint types,
provenance fields, time ranges, handwritten lists, and competency questions.
It prints one line per problem and exits with status 1 when it finds any:

```bash
uv run scripts/check_graph.py references/example-graph.json
```

Replace the example with your own graph file in the same JSON layout. For an
RDF store, use SHACL shapes instead.
[Schema and validation](references/schema-and-validation.md) has the full list
of checks and a SHACL example.

## When to read which reference

Read a reference file only when the task needs it. Each one starts with a short
header saying what it covers.

| Read this file | When |
| --- | --- |
| [references/modeling-rules.md](references/modeling-rules.md) | You're deciding what is a node, an edge, or a card field, placing a fact on an entity or relationship card, promoting a relationship, or generating lists from edges. It has the imatinib cards and the trial, inhibition, and no-main-participant examples. |
| [references/scoping-and-questions.md](references/scoping-and-questions.md) | You're starting a graph or setting its scope, and need to write the competency questions and turn them into tests. |
| [references/identifiers-and-entity-resolution.md](references/identifiers-and-entity-resolution.md) | You're choosing ID namespaces or CURIE spellings, minting local IDs, retiring IDs, or merging duplicate entities across sources. |
| [references/provenance-and-evidence.md](references/provenance-and-evidence.md) | You're deciding what source, evidence, method, license, and confidence fields go on a relationship card, or handling conflicting facts. |
| [references/schema-and-validation.md](references/schema-and-validation.md) | You're writing the schema table, setting type rules, or setting up validation with `scripts/check_graph.py` or SHACL. |
| [references/storage-versioning-and-size.md](references/storage-versioning-and-size.md) | You're choosing between a property graph, RDF, and files, setting up scripted rebuilds, manifests, and changelogs, or deciding whether a new type earns its place. |
| [references/example-graph.json](references/example-graph.json) | You need a worked JSON layout (schema, entities, relationships, questions) to copy for your own graph or to test the validator. |
| [references/sources.md](references/sources.md) | You want the published sources behind the skill, with links. |
