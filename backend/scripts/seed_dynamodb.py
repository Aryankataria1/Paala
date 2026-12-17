"""Load seed farmers into the deployed DynamoDB fields table.

    python backend/scripts/seed_dynamodb.py <FieldsTableName>
"""

import json
import pathlib
import sys
from decimal import Decimal

import boto3

table = boto3.resource("dynamodb").Table(sys.argv[1])
path = pathlib.Path(__file__).resolve().parents[1] / "data" / "seed_farmers.json"
farmers = json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)
with table.batch_writer() as w:
    for f in farmers:
        w.put_item(Item=f)
print(f"Seeded {len(farmers)} farmers into {sys.argv[1]}")
