# Licences

The code is **MIT**. Each run lists the components it used in its paradata `components`, each with its own licence or
terms, as declared in [`setup/para_config.txt`](../../setup/para_config.txt).

> [!IMPORTANT]
> The licences below are those of the components a run used, **not the licence of the files it produces**. Each run
> lists the components it used, each with its own licence or terms. No licence of an output is computed: the rights in
> an output follow the source document, and whoever holds them states them; for the AMČR pilot, AMČR.

[para_config.txt](../../setup/para_config.txt) declares each component (models, data, APIs) and its licence, and
[para_licenses.py](../../para_licenses.py) normalises the licence names, so the licensing owner can adjust them
without touching the logger. Components flagged `always` are listed for every run; components flagged `conditional`
only when the script that uses them records it. For this repository:

| Component                                                                         | Licence         | Listed      | Used by                                                                                     |
|-----------------------------------------------------------------------------------|-----------------|-------------|---------------------------------------------------------------------------------------------|
| alto-tools (https://github.com/cneud/alto-tools) — vendored, see below            | Apache-2.0      | always      | page split, statistics, alto-tools text extraction                                          |
| FastText (https://huggingface.co/facebook/fasttext-language-identification)       | CC BY-NC 4.0    | always      | language identification (`classify_TEXT.py`)                                                |
| Qwen2.5-0.5B (https://huggingface.co/Qwen/Qwen2.5-0.5B)                           | Apache-2.0      | conditional | perplexity scoring (default, `classify_TEXT.py`)                                            |
| distilgpt2                                                                        | Apache-2.0      | conditional | perplexity scoring (English-only alternative)                                               |
| **LayoutLMv3** through LayoutReader (https://huggingface.co/hantian/layoutreader) | CC BY-NC-SA 4.0 | conditional | LayoutReader text extraction (`extract_LytRdr_ALTO_2_TXT.py`) and `/process` on ALTO        |
| GLM-4v-9b (https://huggingface.co/THUDM/glm-4v-9b)                                | glm-4           | conditional | generative OCR extraction (`extract_LLM_ALTO_2_TXT.py`)                                     |
| **pypdfium2** (PDFium) — PDF text layers                                          | Apache-2.0 [^p] | conditional | text-lines PDF reading (`text_split.py`, `/process`)                                        |
| **charset-normalizer** — encoding detection                                       | MIT             | conditional | text-lines non-UTF-8 plain text (`text_split.py`, `/process`)                               |
| Clef, Clef-Flash, Strands Decider 2B — decision models                            | Apache-2.0      | conditional | decision-model experiments, parked during the AMČR pilot (`tools/decide_lines.py --decide`) |

[^p]: pypdfium2 is dual-licensed Apache-2.0 **or** BSD-3-Clause; `para_licenses` does not parse SPDX `OR`, so it
is recorded as Apache-2.0 (either is permissive). The text-lines readers use no other licensed component: DOCX,
XLSX, PPTX, ODF, EPUB, HTML and XML are read with the standard library and lxml.

Every run lists the FastText weights, which are **CC BY-NC 4.0** (non-commercial). A run with the LayoutReader method
also lists LayoutLMv3, **CC BY-NC-SA 4.0** (non-commercial **and** share-alike).

> [!NOTE]
> Paradata 3.0 has no `license`, `license_url` or `license_detail` field: no licence is calculated
> ([older records and crates](https://ufal.github.io/atrium-project/ecosystem/licences/#older-records-and-crates)
> on the hub explains the field older paradata carry).

The samples in [`data_samples/`](../../data_samples/README.md) carry their own licence,
[`data_samples/LICENSE`](../../data_samples/LICENSE).
