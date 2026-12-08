# Numerical and derivation checks

Run this module when the scope includes numerical kernels, optimization,
simulation, Monte Carlo, or statistical routines. Goal: check that the
math is right and stable, not just that it runs.

## Re-derive critical formulas

For each formula the code implements (objectives, gradients, update rules,
test statistics, likelihoods):

1. Write the formula as the code computes it, and as the source document
   defines it. Compare term by term.
2. Re-derive with a computer algebra system where feasible. Example:

   ```python
   import sympy as sp
   x, y = sp.symbols("x y", real=True)
   f = x**2 + y**2
   grad = [sp.diff(f, v) for v in (x, y)]  # compare with the implementation
   ```

3. Check limit and boundary behavior: the formula at zero, at the domain
   edge, with extreme inputs.

Every deviation from the source document is a finding with a verbatim
anchor on both sides (code line, document line).

## Stability checks

- **Conditioning**: operations that amplify small input errors (ill-conditioned
  matrices, near-collinear designs, divisions by quantities that can
  approach zero). Flag divisions without guards.
- **Cancellation**: subtracting nearly equal quantities; sums of mixed-sign
  magnitudes. Suggest a stable reformulation when one exists.
- **Overflow and underflow**: products or exponentials that can leave the
  type's range; log-space tricks where appropriate.
- **Comparisons**: exact `==` on floats; tolerances missing where
  convergence or equality is tested.
- **Accumulation order**: reductions over large arrays whose result depends
  on summation order, especially in parallel code.
- **Randomness**: the generator seeded and recorded; the distribution used
  matches the one claimed; sampling without replacement where the design
  says without replacement.

For each, state the realistic input that triggers the problem. A risk with
no realistic trigger is a question, not a finding.

## Approximations

- Documented truncation order (for example `O(h^3)`) and an error estimate;
  convergence tested at more than one resolution where practical.
- Linearizations: the linearization point, the valid domain, and behavior
  outside it.
- Surrogates or emulators: compared against ground truth on held-out cases,
  with the comparison data named.

## Deviations from standards

When the implementation deviates from a cited standard or a reference
implementation (NumPy/SciPy routines, published algorithm papers), record:

```markdown
### Deviation: [short title]
- Standard or reference: [name, section or paper]
- Requirement: [what the standard says]
- Implementation: [what the code does]
- Risk: [what can go wrong, and for whom]
- Mitigation or justification: [documented reason, if any]
```

## Useful references for the reviewer

- IEEE 754 (floating-point arithmetic) and Goldberg, "What Every Computer
  Scientist Should Know About Floating-Point Arithmetic" (1991)
- ASME V&V 20 / NASA-STD-7009 for verification and validation practice
- The algorithm's original paper, for the derivation the code should match

Cite what you actually checked. Do not cite a standard you did not open.

## Severity

- A formula that does not match its source document: `high`, `researcher`
  if the source itself is ambiguous, `conditional` otherwise.
- A stability risk with a realistic trigger that can change reported
  numbers: `high`, `conditional`.
- A stability risk with a theoretical trigger only: `medium` or a question.
