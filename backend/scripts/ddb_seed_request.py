"""Write DynamoDB update requests for the seed farmers (stdlib only, for the AWS CLI).

    python backend/scripts/ddb_seed_request.py <FieldsTableName> <out_dir>
    aws dynamodb update-item --cli-input-json file://<out_dir>/f001.json   (one per farmer)

Updates only the seed attributes and removes the old fixed `stage`, so contacts
(phone, email) added from the dashboard survive every redeploy.
"""

import json
import pathlib
import sys


def to_attr(v):
    if isinstance(v, bool):
        return {"BOOL": v}
    if isinstance(v, (int, float)):
        return {"N": str(v)}
    return {"S": str(v)}


table, out_dir = sys.argv[1], pathlib.Path(sys.argv[2])
out_dir.mkdir(parents=True, exist_ok=True)
for old in out_dir.glob("*.json"):
    old.unlink()
seed = pathlib.Path(__file__).resolve().parents[1] / "data" / "seed_farmers.json"
farmers = json.loads(seed.read_text(encoding="utf-8"))
for f in farmers:
    attrs = {k: v for k, v in f.items() if k != "farmer_id"}
    names = {f"#a{i}": k for i, k in enumerate(attrs)}
    values = {f":v{i}": to_attr(v) for i, v in enumerate(attrs.values())}
    expr = "SET " + ", ".join(f"#a{i} = :v{i}" for i in range(len(attrs)))
    if "stage" not in attrs:
        names["#stage"] = "stage"
        expr += " REMOVE #stage"
    req = {"TableName": table, "Key": {"farmer_id": {"S": f["farmer_id"]}},
           "UpdateExpression": expr, "ExpressionAttributeNames": names,
           "ExpressionAttributeValues": values}
    (out_dir / f"{f['farmer_id']}.json").write_text(json.dumps(req, ensure_ascii=False), encoding="utf-8")
print(f"{len(farmers)} farmers -> {out_dir}")
