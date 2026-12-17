"""Write a DynamoDB batch-write request for the seed farmers (stdlib only, for the AWS CLI).

    python backend/scripts/ddb_seed_request.py <FieldsTableName> <out.json>
    aws dynamodb batch-write-item --request-items file://out.json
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


table, out = sys.argv[1], sys.argv[2]
seed = pathlib.Path(__file__).resolve().parents[1] / "data" / "seed_farmers.json"
farmers = json.loads(seed.read_text(encoding="utf-8"))
if len(farmers) > 25:
    sys.exit("batch-write-item takes at most 25 items")
request = {table: [{"PutRequest": {"Item": {k: to_attr(v) for k, v in f.items()}}} for f in farmers]}
pathlib.Path(out).write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")
print(f"{len(farmers)} farmers -> {out}")
