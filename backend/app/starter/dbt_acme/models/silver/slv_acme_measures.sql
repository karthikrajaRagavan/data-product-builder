-- Silver: one row per corrective or preventive action.
select
    cast(measure_id as integer) as measure_id,
    reference_no as serial_number,
    trim(action_text) as action_text,
    case cast(priority_code as integer) when 1 then 'high' when 2 then 'medium' else 'low' end as priority,
    cast(closed_flag as integer) = 1 as is_closed,
    cast(group_wide_flag as integer) = 1 as is_central,
    cast(responsible_plant_id as integer) as plant_id,
    cast(raised_by_plant_id as integer) as created_by_plant_id,
    lower(origin) as source,
    cast(created_at as timestamp) as created_at,
    cast(cast(created_at as timestamp) as date) as created_date
from {{ source('bronze', 'brz_acme_measures') }}
