-- Silver: one row per safety event, typed and cleaned. Observation types are trimmed and lower snake case, and the
-- derived flags say which events count as injuries, recordable injuries and lost-time injuries.
with events as (
    select
        cast(incident_id as integer) as incident_id,
        cast(plant_id as integer) as plant_id,
        trim(plant_name) as plant_name,
        trim(division_name) as division,
        country_code,
        cast(occurred_at as timestamp) as incident_at,
        cast(cast(occurred_at as timestamp) as date) as incident_date,
        replace(lower(trim(event_type)), ' ', '_') as observation_type,
        replace(replace(lower(trim(event_group)), ' & ', '_'), ' ', '_') as observation_group,
        cast(closed_flag as integer) = 1 as is_closed,
        cast(consequence_flag as integer) = 1 as has_consequences,
        cast(nullif(cast(cost_amount as string), '') as decimal(14, 2)) as cost,
        lower(replace(trim(person_category), ' ', '_')) as person_type,
        cast(reporter_id as integer) as reported_by_id,
        nullif(trim(cast(external_person as string)), '') as external_person_name,
        fiscal_year,
        cast(fiscal_quarter as integer) as fiscal_quarter
    from {{ source('bronze', 'brz_acme_incidents') }}
)
select
    *,
    observation_type in ('first_aid', 'medical_treatment', 'lost_time_injury') as is_injury,
    observation_type in ('medical_treatment', 'lost_time_injury') as is_recordable,
    observation_type = 'lost_time_injury' as is_lost_time,
    observation_type = 'near_miss' as is_near_miss
from events
