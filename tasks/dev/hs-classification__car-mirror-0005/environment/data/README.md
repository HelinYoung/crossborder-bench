# Offline data snapshot

## `product.json`

One product record adapted from HSCodeComp (https://huggingface.co/datasets/ATH-MaaS/HSCodeComp), release task_id `590`.
It contains the product title, attributes, price and platform category path.

## `hts_2025_revision_15.json.gz`

A gzip-compressed JSON derived from the USITC Harmonized Tariff Schedule, **2025 Revision 15 (June 23, 2025)**.
Source statistics are in `metadata`: {"source": "USITC HTS 2025 Revision 15 (June 23, 2025)", "total_records": 35950, "codes_with_htsno": 29932, "ten_digit_codes": 19733, "parent_nodes": 14713}.

Read it with Python:

```python
import gzip, json
with gzip.open('/app/data/hts_2025_revision_15.json.gz', 'rt', encoding='utf-8') as f:
    hts = json.load(f)
# hts['codes'][code] -> dict with desc / formatted / general_duty / special_duty / indent
# hts['tree'][parent] -> list of child code dicts
```

Codes in `codes` and `tree` are punctuation-free digit strings. `formatted` is display form only.
The snapshot is frozen: do not attempt to fetch updated tariffs or search the web.
