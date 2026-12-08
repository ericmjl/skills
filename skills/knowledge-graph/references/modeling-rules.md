# Modeling rules: nodes, edges, and cards

This file covers the four core modeling rules in full: what becomes a node
versus an edge, entity cards and relationship cards (with the imatinib
example), promoting a relationship to an entity, and generating lists from
edges.

## Contents

- [Nodes are things, edges are relationships between two things](#nodes-are-things-edges-are-relationships-between-two-things)
- [Entities with cards, relationships with cards](#entities-with-cards-relationships-with-cards)
- [Promote a relationship to an entity](#promote-a-relationship-to-an-entity)
- [Don't copy edges onto entity cards](#dont-copy-edges-onto-entity-cards)

### Nodes are things, edges are relationships between two things

"Nodes are nouns, edges are verbs" is a useful starting point. Ontology guides
and the Hetionet project both use it as a first test: you read a sentence, find
its noun phrases, and make each one a node; then you find its verb and make
that an edge. For "Imatinib inhibits BCR-ABL", this gives you an `imatinib`
node, a `bcr-abl` node, and an `inhibits` edge between them.

The slogan misses three common cases, so use a better framing: **nodes are
things, and edges are relationships between two things.**

- **Many edges aren't verbs.** Relationship names such as `part_of`,
  `located_in`, `subclass_of`, and `has_dose` describe how two things relate
  without being actions. For example, "The kinase domain is part of BCR-ABL"
  becomes the edge `kinase-domain --part_of--> bcr-abl`.
- **A verb with more than two participants, or with properties of its own,
  becomes a node.** "Drug X inhibited Target Y at 10 nM in assay Z" names
  three participants (the drug, the target, and the assay) and carries its
  own measurement (10 nM). Model the event as an Inhibition or Experiment
  node, and connect that node to the drug, the target, and the assay with
  simple edges. See [Promote a relationship to an entity](#promote-a-relationship-to-an-entity).
- **Some nodes aren't nouns.** Literal values such as numbers, dates, and
  strings can be nodes too, for example the year `2001` in
  `imatinib --approved_in--> 2001`. In this skill's card model, a literal that
  describes one entity usually goes on that entity's card as an attribute
  (see the next section). It becomes a node in its own right mainly in a
  format that represents every value as a node, such as RDF.

### Entities with cards, relationships with cards

Model the graph as two kinds of record:

- An **entity** is a thing with an identity of its own, such as a drug, a
  protein, a disease, a person, or a paper. Each entity has an **entity
  card**.
- A **relationship** is a connection between two things. Each relationship
  has a **relationship card**, which records the edge and everything that's
  true about that connection.

**The test for where a fact goes:** if a fact mentions another thing that is
(or should be) an entity, it's a relationship. If it's true of the entity on
its own, it goes on the entity card.

Large public graphs use the same split. A Wikidata statement can carry
qualifiers, references, and a rank, and a Biolink Model association can carry
qualifiers, sources, and publications. Those are relationship cards under
other names.

#### What goes on an entity card

An entity card holds what the thing is on its own:

- Name
- Aliases (other names, spellings, and abbreviations)
- Type (drug, protein, disease, person, organization, paper)
- Identifiers in outside databases (for example a ChEMBL or DrugBank ID for a
  drug, or an ORCID for a person)
- Definition
- Short description
- Plain attributes, such as molecular weight or founding year

#### What goes on a relationship card

A relationship card holds facts about the connection itself:

- Evidence and sources
- Confidence
- Conditions, such as dose, cell type, and assay
- Time range
- Mechanism or direction

#### Worked example: imatinib

Take two facts about imatinib:

- "Imatinib is a small molecule, approved in 2001." Both parts are true of
  imatinib on its own, so they go on imatinib's entity card.
- "Imatinib inhibits BCR-ABL." This mentions another entity, BCR-ABL, so
  it's an edge: `imatinib --inhibits--> bcr-abl`. Its relationship card holds
  the IC50 (the concentration that cuts the target's activity in half), the
  assay, and the papers that support the claim.

```yaml
# Entity card
id: chembl.compound:CHEMBL941
type: drug
name: Imatinib
aliases: [Gleevec, Glivec, STI-571]
identifiers:
  drugbank: drugbank:DB00619
drug_class: small molecule
approval_year: 2001
```

```yaml
# Relationship card
subject: chembl.compound:CHEMBL941
predicate: inhibits
object: local:bcr-abl
ic50: <value from the source, e.g. 100 nM>
assay: <assay name and format>
primary_source: <paper or database record>
method: curated
confidence: <high | medium | low, with the reason>
```

The assay appears here on the relationship card as a condition. If the assay
itself becomes something that other facts point at, such as a published assay
protocol with its own results, make it an entity and promote the relationship,
as the next section describes.

### Promote a relationship to an entity

**Promote a relationship to an entity when either of these is true:**

1. **It involves more than two things.** A single edge connects exactly two
   nodes. When a fact links three or more things, give the fact its own node
   and connect that node to each participant.
2. **Other facts need to point at it.** If you want to say that a later study
   confirmed, contradicted, or measured a relationship, that later fact needs
   a node to point to. Promote the relationship so it has one.

The W3C note on n-ary relations describes the same pattern: create an
individual that stands for the relationship and link it to every participant.
When you promote a relationship, the conditions that were on its relationship
card (dose, assay, time range, evidence) move to the new entity's card. The
simple edges from the new entity to its participants only record who took
part.

#### Worked example: a clinical trial

"Trial T tested imatinib in patients with chronic myeloid leukemia (CML) and
improved survival" links four things: the drug, the disease, the patient
population, and the outcome. Make the trial an entity:

```text
trial-T --tested-->   imatinib
trial-T --studied-->  cml
trial-T --enrolled--> cml-patients
trial-T --reported--> improved-survival
```

A second fact, "A 2010 follow-up confirmed the survival benefit of trial T",
can now point at `trial-T` directly.

#### Worked example: an inhibition event

"Drug X inhibited Target Y at 10 nM in assay Z" becomes an Inhibition or
Experiment node:

```text
inhibition-1 --compound--> drug-x
inhibition-1 --target-->   target-y
inhibition-1 --assay-->    assay-z

inhibition-1 entity card:
  concentration: 10 nM
  evidence: <source>
```

#### Worked example: an event with no main participant

A drug-interaction report links a patient, two drugs, and a clinical outcome,
and none of them is the "owner" of the report. This is the case the W3C note
calls an n-ary relation with no distinguished participant. Model the report as
its own entity, such as `interaction-report-17`, and connect it to the patient,
both drugs, and the outcome.

#### How to choose

Keep a two-party edge with a relationship card when the fact links exactly two
entities and nothing else needs to refer to it. Promote it when it links more
than two entities, or when you expect other facts to point at it. If you
promote early, you carry an extra node. If you promote late, you have to
rewrite edges. When you're unsure, ask whether anyone will ever want to make
a statement about this relationship; if they will, promote it.

### Don't copy edges onto entity cards

An entity card can be tempting to fill with lists of related things, such as
`targets: [bcr-abl, kit, pdgfra]` on imatinib's card. **Generate such a list
from the entity's edges instead of writing it by hand.** A handwritten copy
and the edges are two records of the same fact, and they'll drift apart as
soon as one of them changes.

If you want a readable card or page for an entity, build the "targets" list at
read time or build time by collecting every `inhibits` or `targets` edge that
starts at that entity. Store the edges once, and derive every list from them.
Reverse edges follow the same rule. Store each relationship in one direction
and generate the inverse (`inhibited_by`) when a consumer needs it.
