# Named vector identity

Text, captions, account descriptions and OCR vectors use the general text encoder. Visual vectors use the VL encoder. Each activated named vector records the serving contract ID, output width and distinct document and query prompt hashes in Qdrant collection metadata. Writers verify the actual inference result before writing a point. Dashboard searches verify the corresponding query response and filter hits by stored contract ID. In visual search the dashboard encodes the query separately for text fields and visual fields.

## Provision a new or empty collection

Set the normal inference and Qdrant endpoints. Probe only the lanes you intend to activate. The command uses synthetic input and can load the selected models.

```bash
python3 scripts/probe_embedding_contracts.py --model text > /path/to/text-pins.json
QDRANT_EMBEDDING_CONTRACTS_FILE=/path/to/text-pins.json \
  QDRANT_TEXT_VECTOR_SIZE=1024 QDRANT_COLLECTION=new_collection \
  python3 scripts/init_qdrant.py
```

Use the width returned by the probe for your deployment. For visual retrieval use `--model both` and supply the reported width for `QDRANT_VL_VECTOR_SIZE`. The dashboard query prompt used by the probe comes from `RESEARCH_QUERY_EMBEDDING_PROMPT`; use the same value as the dashboard. Keep the approved pin file in deployment configuration. New pins can be applied to an empty collection. A populated collection with incompatible or missing pins requires a separately named, explicitly planned rebuild.

## Migrating stored evidence

Re-embed from canonical records through the text backfill and media enrichment paths into the new collection. Configure writers to use the verified target during the migration and account for updates and deletes before promotion. Check the source and rebuilt point counts and labeled retrieval results for each named vector. Once those checks pass, switch the application's Qdrant alias in one alias-update transaction; retain the old collection and its original encoder for rollback. Deployments using a concrete collection name must first configure the application to use the intended alias. Legacy records without a verified contract are excluded from contract-aware search.
