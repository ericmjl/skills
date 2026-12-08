# Storage, versioning, and keeping the model small

This file covers choosing a storage model by your tools (property graph, RDF
with RDF-star, plain RDF, files), versioning every build and rebuilding from
sources, and keeping the model small.

## Contents

- [Choose a storage model by your tools](#choose-a-storage-model-by-your-tools)
- [Version every build and rebuild from sources](#version-every-build-and-rebuild-from-sources)
- [Keep the model small](#keep-the-model-small)

### Choose a storage model by your tools

Property graphs (nodes and edges carry key-value properties, as in Neo4j) and
RDF graphs (global identifiers and triples) can hold the same knowledge. Hogan
and colleagues note that property graphs translate to directed edge-labelled
graphs and back without losing information, and that the choice often comes
down to the tools you have. Pick the model your tools support well, and keep the
modeling rules the same whichever one you pick.

- **Property graph:** the relationship card becomes the edge's properties, and a
  promoted relationship becomes a node.
- **RDF with a store that supports RDF-star:** a statement can be the subject of
  other statements, which is the shape of a relationship card. The RDF-star
  report is a W3C Community Group report, so check your store's support.
- **Plain RDF:** a triple can't carry properties, so you need a helper node. The
  W3C n-ary note says such a node usually needs no meaningful name, and warns
  that building classes for n-ary relations limits some OWL constructs and adds
  maintenance. Standard RDF reification also exists, but a reified statement
  doesn't assert the underlying triple, so keep the plain triple as well when
  you want it asserted. A named graph per source is a cheap way to carry
  provenance.
- **Files (JSON, YAML, Markdown):** one file per entity card and one record per
  relationship card works. The bundled example in `references/example-graph.json`
  shows the layout.

### Version every build and rebuild from sources

- **Build the graph with a script from the raw sources, and treat the output as
  generated.** SPOKE is rebuilt weekly by scripts that download each source, check
  it for integrity and completeness, and write one table of nodes and one of
  edges. Put corrections in an override file that the script reads, so they
  survive the next rebuild.
- **Keep a source manifest.** For each source, record the name, URL, version or
  retrieval date, license, and a checksum. Hetionet names the exact version of
  each source it used, for example DrugBank 4.2 and SIDER 4.1.
- **Version each release and keep a changelog** of added, removed, and changed
  IDs and types. OBO Foundry principle 4 asks for documented versioning with
  each release marked and stored, and principle 13 asks you to announce major
  changes before release.
- **Check licenses before you merge a source.** The Hetionet authors report that
  legal barriers to reuse needed careful attention. Carrying the license on each
  edge lets you drop a restricted source later without a rewrite.
- **Plan for freshness.** Noy and colleagues name coverage, correctness, and
  freshness as the three determinants of a graph's usefulness. Store the
  retrieval date on each edge and schedule refreshes for sources that change
  quickly.
- **Make schema changes additive when you can.** A rename or a changed meaning
  is a new version, and the old name needs a migration note.

### Keep the model small

Noy and McGuinness say an ontology shouldn't hold every possible fact,
property, or distinction in the domain, and Hogan and colleagues list
conciseness as a quality dimension. Hetionet shows what that looks like. Its
authors found that several kinds of gene sets carried highly redundant
information for their prediction method, so they cut those node types from 14
to 3, and they used only subsets of large ontologies: 137 disease terms, and 402
anatomy terms after excluding overly broad or arcane ones.

In practice: add a type only when a question fails without it, retire types no
question uses, subset large source ontologies to the terms your questions
touch, and build one thin slice end to end (one source, two or three types,
validation, one query) before you scale.
