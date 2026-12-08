# Scoping the graph by questions

This file covers how to scope a knowledge graph by the questions it must
answer (competency questions) and how to turn those questions into tests.

### Scope the graph by the questions it must answer

Noy and McGuinness start their ontology guide with the domain and scope: what
the model covers, what it's for, which questions it should answer, and who
maintains it. Hogan and colleagues add that you can turn those competency
questions into queries and run them against test data to check the design.
Both steps change what you build:

- Write 5 to 15 questions in the users' words. For example: "Which drugs
  inhibit this target?" and "Which trials tested this drug in CML patients?"
- For each question, list the entity types, relationship types, and card fields
  needed to answer it. A type, relationship, or field that no question needs
  stays out of the first version.
- Turn each question into a query or a short function, and keep them as tests
  to run on every build. A question that returns nothing shows a gap in the
  model or the data.
- Name who will use and maintain the graph.

Noy and McGuinness also suggest generalizing or specializing no more than one
level beyond what the application needs.
