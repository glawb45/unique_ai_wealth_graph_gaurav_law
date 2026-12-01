# Part 4 assumptions

Every number below is used by `src/wealthgraph/part4_score.py`.

- Equity sold per priced round: 15%-25% of post-money (benchmark range).
- Post-money valuation = round size / dilution. Round size = Form D 'total amount sold' (else 'total offering amount'). A Form D can aggregate several closes, SAFEs or convertible notes, so this is an approximation of a priced round.
- Founding-team ownership after the round, by round size:
  - < $3.0M: pre-seed/seed, team 55%-75%
  - < $15.0M: seed/Series A, team 35%-60%
  - < $50.0M: Series A/B, team 25%-45%
  - < $150.0M: Series B/C, team 15%-35%
  - < inf: growth, team 8%-25%
- Non-founder executive: 0.5%-2%. Independent director: 0.1%-1%. Investor-side directors: not estimable from the company.
- Founder status is INFERRED (Form D has no 'founder' field): explicit 'founder' title, or CEO/President + director at a company <= 12 years old, or officer + director at a company <= 8 years old with <= 3 such people.
- Band = geometric mean of the low/high estimate: <$5M, $5-30M, $30-100M, $100M+.
- Liquidity: company is itself a filer on an S-1/F-1/S-4/425 since window start -> '<12 months'; named in someone else's S-4/425 -> 'possible, verify' (8-K mentions ignored as noise); Form D business-combination flag -> '<12 months'; >= 8 years old and raising >= $50M -> '1-3 years, low confidence'; otherwise 'cannot tell'.
- Introduction path: Strong = shares the company's board with a fund professional (a person also named on a fund's Form D); Medium = same Form D as a fund professional, or the person is a public-company insider; Weak = on another Form D with a fund professional; None found otherwise. In production the anchor set would be the bank's own clients/relationships instead of fund professionals.

Limits: paper value of one company; no preference stack; no secondary sales; no other assets; founder inference can be wrong; common names can collide.
