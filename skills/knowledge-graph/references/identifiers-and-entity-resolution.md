# Identifiers and entity resolution

This file covers stable identifiers from existing vocabularies (CURIEs, one
spelling per namespace, local IDs, ID stability) and how to resolve duplicate
entities on purpose.

## Contents

- [Use stable identifiers from existing vocabularies](#use-stable-identifiers-from-existing-vocabularies)
- [Resolve duplicate entities on purpose](#resolve-duplicate-entities-on-purpose)

### Use stable identifiers from existing vocabularies

Identifiers decide whether two sources can be joined, so settle them early.

- **Give each entity one stable ID from the authoritative namespace for its
  kind of thing**, such as ChEMBL for compounds, UniProt for proteins, and MONDO
  for diseases. Hetionet took its nodes from standard terminologies to enable
  integration and prevent duplicate concepts, and chose each terminology partly
  by how easily other vocabularies map onto it. The Biolink Model likewise takes
  entity IRIs (Internationalized Resource Identifiers) from community ontologies.
- **Write IDs as prefixed names (CURIEs) with one spelling per namespace**, such
  as `chembl.compound:CHEMBL941` or `uniprot:P00519`. The Bioregistry paper
  reports that a single UniProt entry can be written with at least seven
  different URIs and three different CURIE forms across resources, so sources
  that use different forms won't join cleanly. Use a registry such as the
  Bioregistry to pick the spelling, normalize every ID when you ingest it, and
  check the local part against the registry's pattern.
- **Key on IDs.** Names, labels, and symbols are ambiguous. Hetionet mapped
  genes by symbol only when nothing else was available, and called it a
  disfavored method.
- **Reuse relationship names too.** OBO Foundry principle 7 says to reuse
  existing relations, such as those in the Relations Ontology, and the Biolink
  Model offers a ready predicate hierarchy. Invent a new relationship type only
  when none fits, and define it in one sentence.
- **Mint your own ID only when no outside ID exists**, such as for a fusion
  protein, a promoted event node, or an internal concept. Use a
  local prefix and a meaningful or opaque slug, for example `local:bcr-abl`, and
  add an external ID to the card if one appears later.
- **Keep every outside ID on the entity card**, including cross-references from
  other vocabularies. They're the join keys for entity resolution, covered in the next section of
  this file.
- **Keep an ID's meaning fixed.** OBO Foundry principle 19 says that when a
  change would alter what a term refers to, you create a new term with a new ID.
  When an entity splits or merges, mark the old ID obsolete with a pointer to
  its replacement, keep it resolvable, and never reuse it. Noy and colleagues
  describe companies that merge or split and discoveries that break one entity
  into several as common sources of identity trouble.

### Resolve duplicate entities on purpose

Practitioners at five large companies still rank entity disambiguation among
their top problems (Noy and colleagues), and PrimeKG's authors report that
disease vocabularies disagree widely: autism spectrum disorder has 192 subtypes
in one vocabulary, 37 in another, and 6 in a third. Plan for it from the start.

1. **Match on shared external IDs first.** Two records that share an ID from the
   same namespace are the same entity unless the namespace says otherwise.
2. **Generate candidate pairs cheaply, then compare.** Christophides and
   colleagues describe entity resolution as blocking (grouping records so you
   only compare plausible pairs), matching (scoring each pair), and clustering.
   Normalize names and aliases (case, punctuation, Greek letters, common
   abbreviations), and compare only records of the same type.
3. **Score with more than names.** Add attributes such as formula, organism,
   parent, or year, which separate entities that share a name.
4. **Merge automatically only above a high score, and send the middle band to a
   person.** PrimeKG grouped disease names with string matching and a text
   similarity cutoff, then had people approve each suggested merge.
5. **Record each merge instead of hiding it.** Keep both source IDs on the
   merged card (`identifiers`), and store the method and score. When a source
   concept is more specific than your node, map it up to the broader node, as
   Hetionet did when it mapped specific disease concepts onto a short list of
   diseases.
6. **Leave ambiguous mentions open.** When text extraction gives you a name
   that fits several entities, keep the candidates or leave the mention
   unresolved. A fact attached to a guess misleads everything downstream.
7. **Pick one backbone vocabulary per entity type** and map the others to it.
8. **Spot-check.** Sample 30 or more merges, check them against the sources, and
   record the error rate with the release.
