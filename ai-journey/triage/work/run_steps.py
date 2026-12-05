"""Step outcomes and failure messages of a copied Dagster run database."""
import json, sqlite3, sys
c = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro&immutable=1", uri=True)
for kind, step in c.execute("select dagster_event_type, step_key from event_logs where dagster_event_type in ('STEP_START','STEP_SUCCESS','STEP_FAILURE') order by id"):
    print(kind, step)
for (event,) in c.execute("select event from event_logs where dagster_event_type='STEP_FAILURE'"):
    error = json.loads(event)["dagster_event"]["event_specific_data"]["error"]
    print(error["message"].strip()[:300])
for (event,) in c.execute("select event from event_logs where dagster_event_type='ASSET_CHECK_EVALUATION'"):
    d = json.loads(event)["dagster_event"]["event_specific_data"]
    print(d.get("check_name"), sorted(d))
