# Scoring rule table

Total 100 points per member. Points are earned by a hit only: a dimension the item
does not constrain has nothing to hit and awards 0, so an item reaches 100 only when it
constrains all five dimensions. Bands: score >= 85 is `high_relevance`, score >= 60 is `suggested`,
anything lower is not returned as a suggestion (`below_threshold`).

Tags are compared after whitespace and case normalisation; `matched_tags` shows the
item's own spelling. Every dimension's points are kept with the match, so the review
screen explains a score without recomputing it.

| Dimension | Points | Hit rule |
|---|---:|---|
| industry | 40 | any shared industry tag |
| qualification | 25 | member holds a required qualification |
| region | 20 | item region covers the member's region |
| company_size | 10 | member size is in the item's target sizes |
| policy_type | 5 | member subscribes to the policy type |

## Hard filters (applied before scoring, in this order)

| # | Filter | Result |
|---:|---|---|
| 1 | company removed by a reviewer for this item | excluded `manual_exclusion` |
| 2 | `personalization_opt_out = true` | excluded `personalization_opt_out` |
| 3 | membership status not `active` | excluded `membership_not_active` |
| 4 | item level province/city/district and the region does not cover the member | excluded `region_mismatch` |
| 5 | a required qualification the member does not hold | excluded `qualification_missing` |

At most 30 members are kept per item, highest score first, ties by company id.
