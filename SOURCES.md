# Sources and provenance

The 8 seed tasks in `tasks/dev/` were adapted from two public, permissively licensed datasets on 2026-12-29. All are marked `verified = false` and live in `dev`: they have not gone through the two-person review required for the frozen `test` split.

| task_id | upstream | upstream id | upstream license |
|---|---|---:|---|
| `hs-classification__dragon-pendant-0001` | HSCodeComp | 0 | Apache-2.0 |
| `hs-classification__switch-charger-0002` | HSCodeComp | 24 | Apache-2.0 |
| `hs-classification__sippy-cup-0003` | HSCodeComp | 323 | Apache-2.0 |
| `hs-classification__plush-bears-0004` | HSCodeComp | 71 | Apache-2.0 |
| `hs-classification__car-mirror-0005` | HSCodeComp | 590 | Apache-2.0 |
| `ecom-metrics__bsr-ranking-0001` | EcomBench | 17 | MIT |
| `ecom-fees__malaysia-transaction-fee-0002` | EcomBench | 25 | MIT |
| `ecom-ads__amc-search-attribution-0003` | EcomBench | 51 | MIT |

The identifiers in the last two columns are stored in each task's `[metadata].source_task_id`.

## HSCodeComp

- Hugging Face dataset: https://huggingface.co/datasets/ATH-MaaS/HSCodeComp
- GitHub directory: https://github.com/ATH-MaaS/Marco-DeepResearch/tree/main/Marco-DeepResearch-Family/HSCodeComp
- Paper: https://arxiv.org/abs/2510.19631
- License: Apache-2.0. A copy is in `third_party/HSCodeComp/LICENSE`, with the upstream `NOTICE` alongside.
- Hugging Face snapshot SHA at download time: `ce9119795acef4ca537b2175e10a3feb7a0ecae9`.
- `data/test_data.jsonl` downloaded from GitHub `main` on 2026-12-29 (blob at commit `a4c9490c4ce81df170dd2bcef3b647ce39dbb152`, sha256 `8f5cf65150c04df10bbcd44985031bd2267a5658578f374102c95244706a9f3c`).

For each of the five selected rows we:

1. Took `product_name`, parsed `product_attributes` into a JSON object, and kept price, currency and the platform category path in `environment/data/product.json`.
2. Did **not** include the original `question` text (which contains the original prompt and web-search instructions) or the answer in the agent-visible environment.
3. Rewrote the prompt as an offline HTS-classification task with a new deterministic JSON output contract.
4. Added an offline copy of the USITC HTS 2025 Revision 15 classification tree (`environment/data/hts_2025_revision_15.json.gz`), derived from the HSCodeComp repository's `code/data/hts_tree.json`.
5. Kept the original `hs_code` label unchanged as the expected answer in `tests/fixtures/expected.json`.

The labels are the upstream expert annotations. We have not independently re-labelled them, which is one reason the tasks remain in `dev` and `verified = false`.

The compressed HTS tree contains the upstream `metadata`, `tree`, and `codes` objects. `hts_tree.json` was downloaded on 2026-12-29 (blob at commit `90d5edcdce5d48596a8945d0dd8328a4c63c6aaf`, sha256 `02505dbf9a3bd2dde04ec02b3bb9a7f0a5b81db5b4ca17df44bfe7b587b6f97f`); the `.gz` file in each task is a deterministic gzip of that JSON.

## EcomBench

- Hugging Face dataset: https://huggingface.co/datasets/Alibaba-NLP/EcomBench
- License: MIT, as declared in the dataset README metadata (copied to `third_party/EcomBench/LICENSE`).
- Hugging Face snapshot SHA at download time: `b62b5afb5f963477634dc6ae4f2d4d8727593002`.
- Source canary: `BENCHMARK DATA SHOULD NEVER APPEAR AS PLAIN TEXT ONLINE. canary GUID EcomBench:1e360c93-2511-45c7-8103-886cff1e5220` (also preserved in `third_party/EcomBench/CANARY.txt` and in each task's instruction comment).

For the three selected items we:

1. Split the original `query` into a question and a structured `options` object in `environment/data/question.json`.
2. Added a new deterministic output contract: `/app/out/answer.json` with one `choice` field (`A`–`D`).
3. Kept the upstream `answer` letter unchanged as the expected answer in `tests/fixtures/expected.json`.

As with HSCodeComp, these are upstream-provided answers, not independently fact-checked by this repository.

## License scope

The upstream components keep their own licenses. The `third_party/` directory contains the license texts and notice needed for redistribution. A repository-wide license for the original harness and docs has not been chosen yet; decide that before making public reuse claims.
