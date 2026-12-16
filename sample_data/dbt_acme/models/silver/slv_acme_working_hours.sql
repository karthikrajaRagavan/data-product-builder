-- Silver: one row per plant per month: people, hours worked (own staff, temporary, external), injuries and lost days.
select
    cast(plant_id as integer) as plant_id,
    trim(plant_name) as plant_name,
    trim(division_name) as division,
    cast(period_start as date) as work_month,
    cast(headcount as decimal(15, 2)) as employees,
    cast(hours_employees as decimal(15, 2)) as hours_own_staff,
    cast(hours_temporary as decimal(15, 2)) as hours_temporary_workers,
    cast(hours_contractors as decimal(15, 2)) as hours_external,
    cast(hours_employees as decimal(15, 2)) + cast(hours_temporary as decimal(15, 2))
        + cast(hours_contractors as decimal(15, 2)) as hours_worked,
    cast(injury_count as integer) as injuries,
    cast(lost_day_count as decimal(15, 2)) as lost_days
from {{ source('bronze', 'brz_acme_working_hours') }}
