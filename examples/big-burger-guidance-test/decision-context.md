# Decision Context — Hamburger Chain Market Share

## Decision

Estimate the **relative market share** among the three large U.S. hamburger chains:

1. McDonald's  
2. Burger King  
3. Wendy's  

This is a **prediction / market-share** decision, not a “which chain should I invest in” ranking for a single buyer. We want a model that explains how customers, marketing, operations, competition, and social issues combine to produce share.

## Desired model form

Use a **single influence network** (not a BOCR control hierarchy). Alternatives sit in the network with the other factors and can influence those factors as well as being influenced by them. Prefer a **richly connected** network rather than a thin hierarchy — peer influence among themes matters.

Do **not** invent a Benefits/Costs/Risks control layer for this decision.

## High-level factors to include

Organize the network around these **themes** (clusters). Exact node names and subfactors should be **proposed by the modeling agent** from domain sense and common ANP practice; the list below is a brief, not a node table.

| Theme | What it covers (high level) | Guidance for subfactors |
| --- | --- | --- |
| Customer segments | Who buys burgers and how groups differ | Suggest 3–5 segments (e.g. occupation / life-stage style groups). Prefer mutually distinct segments. |
| Marketing mix | How chains compete for attention and preference | Cover price, product, place/location, and promotions/deals at minimum; agent may propose one additional modern marketing lever if justified. |
| Contemporary issues | Public and social pressures on QSR brands | Nutrition, packaging waste, recycling, and related packaging concerns. Agent may suggest at most one extra issue if it clearly affects share. |
| Public health / food safety | Trust in food, people, and place | Personnel practices, food safety/quality, and site/environment hygiene. |
| Service and outlet traits | Experience drivers at the restaurant and channel | Speed, seating, parking, delivery, drive-through; agent may propose a digital/order channel trait if it is distinct from classic delivery. |
| Indirect competitors | Other food options that steal occasions | Suggest a small set of cuisine / format alternatives (subs, chicken, pizza, etc.). Keep the set manageable (about 5–8). |
| Time horizon | Short vs medium planning window | Two horizons are enough unless the agent has a strong reason for a third. |

## Influence intent (not a full edge list)

- Customer segments, marketing, traits, health, contemporary issues, competitors, and time all **influence** how the three chains compete for share.  
- Chains **also influence** customer and marketing perceptions (brand presence feeds back into segment and mix priorities).  
- Customer segments should **not** have heavy inner dependence among themselves; other themes may.  
- Ask comparison questions in **influence** language throughout.

The modeling agent should draft an **influence sketch** and a selective connection set. It should **not** assume a pre-published edge list exists unless the user attaches one.

## Alternatives

Fixed:

- McDonald's  
- Burger King  
- Wendy's  

No other chains as alternatives. Indirect competitors are **factors**, not decision alternatives.

## View points to include and fill

Create these perspectives. Each will later hold its own judgments; for structure, include all of them by default unless the reviewer unchecks one.

| View point | Role | What they emphasize |
| --- | --- | --- |
| Default | Primary / blended baseline | Balanced market-share story |
| Marketing Director | Brand and mix | Price, product, deals, location, campaigns |
| Operations Manager | Execution | Speed, drive-through, staffing, site |
| Franchisee | Unit economics and local competition | Deals, location, indirect competitors, short-term horizon |
| Consumer Advocate | Shopper and nutrition | Nutrition, packaging, family/student segments |
| Public Health Expert | Safety and hygiene | Food, personnel, site |
| Sustainability Officer | Environment | Recycling, waste, over-packaging |
| Foodie | Product experience | Product quality, seating/experience, chicken/pizza alternatives as occasion stealers |
| Customizer | Digital and personalization | App/order customization, delivery, deals (if those nodes exist) |

## Out of scope for the first suggestion

- Entering numeric pairwise tables in the plan itself  
- BOCR / formula synthesizers  
- Subnetworks under control criteria  
- Adding fourth hamburger chains as alternatives  

## Success for the suggestion phase

Deliver a reviewable `plan.yaml` + HTML brief that:

1. Names the model form (network + feedback intent).  
2. Proposes concrete cluster/node names under the themes above.  
3. Lists the view points above.  
4. Includes an influence sketch and enough structure to apply into a `.smanp` package after confirmation.  
