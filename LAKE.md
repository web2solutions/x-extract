# Local catalog operations

Spec 034, XNU-352. The product exports public catalog files from a local Postgres instance. The Go process has no database credential. Keep the catalog under the ignored out/ directory on the Mac. Use separate OS access for customer data. Neither the shared training set nor the catalog accepts customer data.

## Build and restore

Build with `GOMAXPROCS=2 go build -p 1 -o out/lake ./cmd/lake`. In the product root set a local read-only DATABASE_URL and an ephemeral LAKE_DEMO_KEY (32 random bytes in hex) in the process environment, then run `bun tools/lake/src/export.ts /private/tmp/catalog-input`. Use the returned directory as EXPORT. Never pass database credentials to the following commands.

```sh
RUN=$(out/lake build "$EXPORT" out/runs "$GUARD") || exit 1
out/lake verify "$RUN" || exit 1
out/lake purge-demo "$EXPORT" "$RUN" || exit 1
out/lake lookup "$RUN" "$PRODUCT_ID" summary.pt
out/lake search "$RUN" "BPC 157"
# Explicit model review only when needed
out/lake ask "$RUN" "BPC 157"
```

Review quality.jsonl. Quarantine directories are intentionally unreadable as runs. Only after review, use `out/lake promote "$RUN" out/releases`. Copy the resulting directory to backup and exercise `out/lake restore "$COPY"` with the original hash as its basename. This checks every file and decodes gold. The product receives the release JSON files under their existing paths and promotion.json at tools/lake/promotion.json. Commit the manifest and matching inputs together. The hosted seed has no live Mac dependency. Gold is a catalog review projection. Source JSON remains byte-identical until a separately reviewed seed change. Never publish an agent decision automatically.

## Collection

Set LAKE_PUBLIC_HOSTS to the private whitespace-separated list of permitted hosts. Supply an array of URL, Source, Class and Quote objects on standard input to `out/lake collect "$GUARD"`. Only approved HTTPS destinations may be fetched. Robots refusal, redirects, forms, missing quotes and unapproved links are gaps. Submit a linked public page as a new request under the same rules. Output lines contain opaque locators and no URL. Only cache responses for the current process.

For a reviewed input use an optional review.json next to complete.json. Registry maps public product IDs to CID, CAS and InchiKey. Evidence contains the collector records. Claims contain Locator, Identity, Field and Value. A claim needs exactly one compatible chemistry match and a literal quoted value. Decisions contain ID, Field, Value, Source, Span and Agent. The decision must match a cited record. Keep original citations and operator precedence. Snapshot spans refer to imported field values, not proof of an external publication.

## Mac resource budget

Run builds sequentially at low priority. Schedule `nice -n 15 out/lake build ...` with a user LaunchAgent StartInterval, without KeepAlive or automatic promotion. Sleep or termination cannot replace the last complete run. Keep training separate from repository checks. The Go CLI limits itself to two execution threads and a soft 384 MiB runtime target. Exact nutrient lookups bypass inference. Text search uses sparse TF-IDF cosine similarity and ranks complete citation groups. Search never loads a model. Only an explicit ask for a top-ranked name can invoke local Ollama, with a 512-token context, two CPU threads and immediate unloading after the response. A busy model lock or non-normal Mac memory pressure causes abstention. An unsupported answer is discarded.

## Local training

Use an isolated Python 3.12 environment with mlx-lm, gguf, numpy and safetensors. No weights belong in Git. Use a matching Qwen2.5-Coder 7B Instruct 4-bit MLX base and Ollama GGUF for the same architecture and revision. Run these steps sequentially.

```sh
python training/review.py "$PRODUCT_ROOT" out/data
python training/train.py "$MLX_BASE" out/data out/adapter
python training/adapter.py "$GGUF_BASE" out/adapter out/review.gguf
cp training/Modelfile out/Modelfile
ollama create xcoach-review:034-v2 -f out/Modelfile
python training/evaluate.py out/data/test.jsonl
```

The rule set supplies synthetic labels for catalog name agreement only. It does not teach pharmacology. The original 18 prompts are a subset of the expanded 42. Checkpoint 120 scored 18/18 and 39/42 respectively before filtering. Keep the exact validator active and the model advisory. Evaluate every imported model since quantization differs across runtimes.

## Contract and model acceptance

Version 1 requires all 37 JSONL families, counts and SHA-256 digests, plus the 27 named seed inputs with individual digests. Re-export older inputs before building or promoting. A confirmed operator nutrient, including zero, takes precedence over its retained snapshot. Kind separates measurements within a field. Decisions must match Kind and Class as well as the cited value and span.

The 39/42 result does not qualify for generation. The evaluator records the Ollama digest and the exact 42-case policy in ~/.cache/xcoach-lake/evaluation.json under the shared lease. Missing, failed or stale evaluations produce abstention. Deterministic retrieval remains available. Evaluation unloads each response immediately. No model or evaluation receipt belongs in source control.
