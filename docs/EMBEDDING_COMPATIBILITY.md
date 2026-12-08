# Named vector identity

Text, captions, account descriptions and OCR vectors use the general text encoder. Visual vectors use the VL encoder. Each activated named vector records the serving contract ID, output width and distinct document and query prompt hashes in Qdrant collection metadata. Writers verify the actual inference result before writing a point. Dashboard searches verify the corresponding query response and filter hits by stored contract ID. In visual search the dashboard encodes the query separately for text fields and visual fields.

## Replace an empty dashboard index

When an empty physical collection has an obsolete schema, keep its name available for rollback. Pick a fresh physical name and a distinct alias. The following commands use operator-supplied names and endpoints.

```bash
python3 scripts/probe_embedding_contracts.py --model both > "$PINS_FILE"
python3 scripts/stage_empty_vector_index.py --url "$QDRANT_URL" \
  --source "$OLD_PHYSICAL" --target "$NEW_PHYSICAL" --alias "$NEW_ALIAS" --contracts "$PINS_FILE"
# Repeat the validated invocation with --apply to add the new collection and alias.
```

The staging tool verifies an exact zero count on the old physical index and requires verified pins for every named vector. It can resume after an interruption. It refuses to adopt an existing collection with different ownership metadata and refuses to replace an alias. For a populated source, backfill canonical records into a separately qualified index and compare labeled retrieval results before any switch.

Verify synthetic writes and searches on an isolated Qdrant instance before production. Select the new alias through `DASHBOARD_QDRANT_COLLECTION`. For a host-network dashboard that shares configuration with bridge-network services, use `DASHBOARD_QDRANT_URL` and `DASHBOARD_TYPESENSE_URL` to select its reachable endpoints. Only verified projection workers should select the alias through `QDRANT_COLLECTION`. Keep their deployment-specific environment with the deployment owner. To roll back a consumer, restore its prior image and environment. Both physical collections and any new writes remain available.

The Go normalizer preserves capture-provided vectors in its evidence record. To project them to Qdrant, provide the matching local-inference `embedding_contract` from the document response, or `embedding_contracts` keyed by vector name for mixed model families. The normalizer resolves the physical index, checks the stored model ID, document prompt and width, and writes the verified contract IDs with the point. Unverified vectors leave the canonical capture and keyword indexing intact. Rejected projections increment `vector_write_errors` in normalizer stats.

Set `NORMALIZER_QDRANT_COLLECTION` to route only the verified normalizer to its target alias. On legacy images whose capture materialization tolerates optional vector-write failures, `NORMALIZER_QDRANT_URL=projectors-only://disabled` prevents those writes from reaching a network endpoint. Test the running image with synthetic captures before using this setting. Independently configured projection workers can then produce vectors from canonical evidence.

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
