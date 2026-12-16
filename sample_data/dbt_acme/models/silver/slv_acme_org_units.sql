-- Silver: one row per organisational unit (the group, a division or a plant), with its parent.
select
    cast(unit_id as integer) as org_unit_id,
    trim(unit_name) as org_unit_name,
    cast(nullif(cast(parent_unit_id as string), '') as integer) as parent_org_unit_id,
    case cast(unit_level as integer) when 1 then 'group' when 2 then 'division' else 'plant' end as org_level,
    cast(tree_left as integer) as lft,
    cast(tree_right as integer) as rgt
from {{ source('bronze', 'brz_acme_org_units') }}
