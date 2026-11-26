from fastapi.responses import Response

from src.services.procurement import export_table
from src.utils.csv_files import write_rows


def procurement_csv(session, plan_id: int, key: str, actor, trial_id: str | None = None):
    table = export_table(session, plan_id, key, actor, trial_id)
    return Response(
        write_rows(table['columns'], table['rows']),
        media_type='text/csv',
        headers={'Content-Disposition': f'attachment; filename="procurement-{plan_id}-{table["key"]}.csv"'},
    )
