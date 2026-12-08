# Schema discipline and validation

This file covers the schema table and type rules, the checks to run on every
build, the bundled `scripts/check_graph.py` validator, and a SHACL example.

## Contents

- [Keep the schema disciplined](#keep-the-schema-disciplined)
- [Validate on every build](#validate-on-every-build)

### Keep the schema disciplined

- **Keep a schema table.** For every relationship type, list the allowed
  subject types, the allowed object types, the direction, a one-sentence
  definition, and its card fields. Hetionet publishes such a table (its
  metagraph) as 11 node types and 24 relationship types. OBO Foundry principle 6
  asks for a textual definition on most classes, and the same habit pays off for
  relationships.
- **A type says what a thing is, and it shouldn't change.** Noy and McGuinness
  advise against types like "chilled wine", because a bottle can leave and
  rejoin that class. Put states and roles on attributes or on edges with a time
  range.
- **Make a new type only when the distinction changes which relationships the
  thing can have.** Protein versus gene qualifies. A drug's color or its
  molecular weight belongs in a field.
- **Use `subclass_of` only for "is a kind of".** A single wine isn't a kind of
  wines, and a kinase domain isn't a kind of kinase. Use `part_of` for the
  second case.
- **Avoid overly general endpoints.** Noy and McGuinness warn against a range
  as broad as "any thing", because it defeats type checking.
- **Allow several types, with one primary.** An entity can be a person and a
  politician. Validate against the primary type and keep the others as tags.
- **Use one name per concept.** Hogan and colleagues count two relationship
  names that serve one purpose (such as `flight` and `flies_to`), and two nodes
  for one city, as representational redundancy.
- **Keep names singular, unique, and unabbreviated.** Noy and McGuinness
  recommend singular names without abbreviations, and OBO Foundry principle 12
  asks for unique names, so readers don't have to guess.
- **Keep time on the relationship card.** A person's job, a drug's approval
  status, and a company's owner change. The identity of the thing doesn't.

### Validate on every build

Turn the schema into checks that fail the build. Hogan and colleagues define a
graph's validity as freedom from constraint violations, and they point to shape
languages for expressing the constraints: SHACL (the Shapes Constraint
Language, a W3C Recommendation) and ShEx. Google's team describes catching
modeling errors at scale with generic checks, such as verifying that a painter
existed before the paintings attributed to them.

Checks worth having from day one:

- Every entity has the required card fields (`id`, `name`, `type`, and any
  field the type requires).
- IDs are unique and match the registry pattern for their prefix.
- Every relationship's subject and object exist.
- Each relationship's subject and object types are allowed by the schema table.
- Every relationship has `primary_source` and `method`.
- Cardinality limits hold, such as one approval year per drug.
- Dates are ordered, and a time range doesn't end before it starts.
- No entity card stores a list that should be generated from edges
  (the fourth modeling rule).
- The competency questions that set the graph's scope return the expected
  answers.
- A report of orphan entities, which are intended in some graphs and a bug in
  others.

`scripts/check_graph.py` performs these checks on the JSON layout in
`references/example-graph.json`:

```bash
uv run scripts/check_graph.py references/example-graph.json
```

For an RDF store, express the same constraints as SHACL shapes. This pair
requires a name and at most one approval year on every drug, and requires every
subject of `inhibits` to be a drug:

```turtle
@prefix sh:  <http://www.w3.org/ns/shacl#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix ex:  <http://example.org/> .

ex:DrugShape a sh:NodeShape ;
    sh:targetClass ex:Drug ;
    sh:property [ sh:path ex:name ; sh:minCount 1 ; sh:datatype xsd:string ] ;
    sh:property [ sh:path ex:approvalYear ; sh:maxCount 1 ; sh:datatype xsd:gYear ] .

ex:InhibitsShape a sh:NodeShape ;
    sh:targetSubjectsOf ex:inhibits ;
    sh:class ex:Drug .
```

Beyond the schema checks, sample 30 or more edges each release and verify them
against their sources. Hogan and colleagues call this semantic accuracy, and a
sample is the practical way to measure it.
