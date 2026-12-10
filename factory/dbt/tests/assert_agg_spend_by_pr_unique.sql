select pr, issue
from {{ ref('agg_spend_by_pr') }}
group by pr, issue
having count(*) > 1
