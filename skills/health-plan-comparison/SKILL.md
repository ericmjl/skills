---
name: health-plan-comparison
description: Compare health or dental insurance plans (ACA marketplace, state exchange, employer, Medicaid) for a person or family, checking which doctors and hospitals are in network, costs for real-life scenarios, and enrollment rules, ending in a clear recommendation.
license: MIT
metadata:
  author: Katherine Cheng
---

# Health plan comparison

Originally written by Katherine Cheng ([@kathch33](https://github.com/kathch33)).

Help someone choose a health (and optionally dental) plan by checking costs and networks against their real needs, then giving a plain-language recommendation they can act on before the enrollment deadline.

## Usage

Use this skill when someone needs to pick a health or dental plan and wants a comparison based on their own doctors, hospitals, expected care, and budget. The [Example prompts](#example-prompts) at the end show typical asks.

## Requirements

- The person's location (state, county or zip code), household size, and expected income for the coverage year.
- The list of providers and hospitals they want to keep, and the care they expect in the coming year.
- Web access, to look up anything that changes yearly (premiums, networks, laws) and to read the current-year plan documents and provider directories.
- A spreadsheet tool that writes `.xlsx` files, for the cost scenarios in step 6.

## What it does

It walks through nine steps: gather the situation, check eligibility, shortlist plans, verify each provider's network status, map hospitals, build cost scenarios in a spreadsheet, compare dental plans when asked, explain enrollment rules, and end with one clear recommendation.

## How it works

### 1. Gather the situation (ask only what's missing)

- State, county or zip code (networks and plans are regional).
- Household size and expected income for the **coverage year**, since subsidies and Medicaid eligibility depend on it.
- Plan source: marketplace or state exchange (for example a state subsidized program such as Massachusetts ConnectorCare), employer, COBRA, Medicaid/CHIP, Medicare bridge.
- Must-keep providers: PCP, specialists, therapists, clinics, hospitals, and any stored samples or records at a specific facility.
- Expected care in the coming year: routine, chronic conditions, prescriptions (name and dose), planned surgery, pregnancy or fertility care, mental health, dental work.
- Priorities, ranked: total cost, specific providers, hospital access, low monthly premium versus low cost at time of care.
- The open enrollment deadline for the desired start date.

### 2. Check eligibility first

- At low or no income, check Medicaid (and in expansion states, the adult income limit). Medicaid is nearly free but has narrower networks and may exclude services (for example IVF), so flag the trade-off rather than assuming it's better.
- Find the subsidy tier or program level the income lands in. Plans within one state program tier often share identical copays and out-of-pocket caps, so the choice comes down to **network and premium**.

### 3. Shortlist plans

- Pull every plan available at the right tier and region from the exchange's plan finder.
- For each, record: premium after subsidy (monthly and yearly), plan type (HMO, EPO, PPO), deductible, out-of-pocket max, PCP / specialist / ER / urgent care / imaging copays, drug tiers, referral rules, and notable exclusions.
- Use the current-year Summary of Benefits and Coverage (SBC) and plan documents. Cite them.
- Note when two plans from one insurer differ only in network (for example a "Select" vs "Complete" product) and say so plainly.

### 4. Verify the network, one provider at a time

- Search each must-keep provider in **each plan's current-year directory**, and cross-check with the exchange's provider search.
- For PCPs, confirm they're **accepting new patients** on that plan, not just listed. Large academic practices are often closed to new patients.
- For specialty clinics, read the clinic's own accepted-insurance page. Watch for qualifiers such as "commercial plan only," "QHP only," or "excludes Medicaid/ACO plans" and explain what each means for an exchange plan. When unclear, mark it ❓ and give the exact question to ask.
- Build a provider-by-plan coverage matrix (✅ / ❌ / ❓) and count how many must-keep providers each plan covers.

### 5. Map hospitals

- List the closest hospitals to the home zip with approximate driving miles.
- Note capabilities that matter to the person: labor and delivery, NICU level, trauma level, pediatric specialty, ER only.
- Mark which plans cover each. Flag outdated sources (old network maps, closed or merged hospitals) and tell the person to confirm in the current directory.

### 6. Build cost scenarios in a spreadsheet

Build a spreadsheet (xlsx) with formulas, not hard-coded totals, with inputs in clearly labeled cells.

- **Routine year:** premiums plus a few PCP and specialist visits and generic drugs.
- **Worst case:** premiums plus the out-of-pocket max.
- **Specific events** the person expects (surgery, pregnancy and delivery, fertility treatment, chronic drug, therapy): list each service with its CPT, HCPCS or CDT code, a typical price with source, the plan's cost-sharing rule, and the person's cost after insurance, capped at the out-of-pocket max.
- **Out-of-network comparison:** when a needed provider is out of network on a cheaper plan, compare (cheaper premium + full self-pay price) against (higher premium + in-network cost). HMOs and EPOs usually pay nothing out of network.
- Note services that no plan covers (for example storage fees) and carry them the same on every plan.
- Include a summary tab ranking plans by total yearly cost per scenario.

### 7. Dental plans (when asked)

- Record premium, deductible, annual maximum, waiting periods, and coinsurance by category (preventive, basic, major). Read carefully whether a percentage is what the plan pays or what the person pays.
- Check frequency limits (cleanings, X-rays, fillings per surface), adult exclusions (crowns, implants), and whether preventive care counts toward the annual max.
- Price a realistic year with CDT codes (for example exam D0120, cleaning D1110, fillings D2391/D2392, root canal D3330, crown D2740, surgical extraction D7240, IV sedation D9239/D9243).
- Point out strategies: splitting treatment across plan years to reuse the annual max, getting a pre-treatment estimate, and checking whether oral surgery is covered under the **medical** plan.

### 8. Enrollment rules

- State the open enrollment deadline for a Jan 1 start.
- Explain qualifying life events for a special enrollment period (marriage, birth or adoption, losing other coverage, moving, income changes that change eligibility) and what doesn't count (a new diagnosis, starting treatment, wanting a different doctor).
- Note side effects, such as marriage changing household income and subsidies.

### 9. Recommend

- Lead with one pick and the 2 to 4 reasons that matter to this person.
- Name the cheaper alternative and exactly what it gives up.
- List the one or two checks that could change the answer, each as a ready-to-ask phone question for the insurer or clinic, for example: "Do you accept [Plan name, exact product and tier] for [year] at [location]?"

### Style

- Plain language, short paragraphs, tables for comparisons, rounded dollars.
- Separate confirmed facts from estimates, and say what's estimated.
- Search the web for anything that changes yearly (premiums, networks, laws) instead of relying on memory.
- Don't give medical advice. Point to the plan, clinic or a navigator for final confirmation.
- Keep personal details out of any file meant to be shared.

## Example prompts

- **General:** "Use the health-plan-comparison skill. I live in [zip], household of [n], expected [year] income about $[x]. Compare marketplace plans and tell me the best one for me."
- **Keep my doctors:** "Here are my doctors and the hospital I prefer: [list]. Which [state] exchange plans cover all of them, and are they taking new patients?"
- **Family with kids:** "Two adults, two kids aged [ages], in [zip]. One child sees a pediatric specialist at [hospital]. Compare plans on total yearly cost and children's hospital access."
- **Chronic condition:** "I take [drug, dose] monthly and see a [specialist] quarterly. Price a full year on each silver plan in [county], including drug tiers."
- **Planning a pregnancy:** "We're planning a pregnancy next year. Compare plans on prenatal care, delivery and NICU at hospitals near [zip], and what we'd pay in total."
- **Fertility care:** "Is [clinic] in network on each plan, and what would one IVF cycle or frozen embryo transfer cost me on each, including if I paid full price on a plan without it?"
- **Early retiree:** "I'm [age], retiring before Medicare, income from savings about $[x]. Compare marketplace plans and how income affects my subsidy."
- **Self-employed or variable income:** "My income next year could be anywhere from $[a] to $[b]. Show how the best plan and my premiums change across that range, including Medicaid."
- **Dental only:** "Compare these dental plans [list or paste]. Assume a checkup, cleaning, two fillings, a root canal with crown and wisdom teeth removal. What do I pay on each?"
- **One clinic:** "Here's [clinic]'s accepted-insurance list: [paste]. Which of my plan options does it actually take, and what should I ask them to confirm?"
- **Mid-year change:** "I'm getting married in [month]. Can I change plans, and how does my spouse's income affect my subsidy?"
- **Employer vs marketplace:** "My employer offers [plan details, payroll cost]. Compare it with marketplace options, including whether I'd even qualify for subsidies."
