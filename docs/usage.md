# Usage

How to run ocr-postprocess from a checkout: building a record from docproc and scoring records, the path the
AMČR pilot uses, and the batch pipeline for research collections, stage by stage. For the service itself (the
published image, its endpoints, errors and limits) read [service/README.md](../service/README.md). Every output
column is listed in [the output reference](reference/outputs.md); every setting in
[configuration](configuration.md).

On this page: [Set up the environment](#set-up-the-environment) ·
[Build the record from docproc](#build-the-record-from-docproc-build_recordpy) ·
[Score an existing record](#score-an-existing-record-score_recordpy) ·
[Run the whole pipeline](#run-the-whole-pipeline) ·
[Step 1: split documents into pages](#step-1-split-documents-into-pages) ·
[Step 2: build the page statistics](#step-2-build-the-page-statistics) ·
[Step 3: extract the text](#step-3-extract-the-text) · [Step 4.1: classify lines](#step-41-classify-lines) ·
[Step 4.2: aggregate page statistics](#step-42-aggregate-page-statistics) ·
[A file that cannot be read](#a-file-that-cannot-be-read) ·
[Call the service instead](#call-the-service-instead) ·
[The command line and the service](#the-command-line-and-the-service) ·
[Ask a decision model about lines](#ask-a-decision-model-about-lines-toolsdecide_linespy)

## Set up the environment

1. Create and activate a virtual environment with Python 3.11, the version of the images and the CI:
    ```bash
    python3.11 -m venv .venv && . .venv/bin/activate
    ```
2. Install the required Python packages. On a machine without a GPU, install torch from its CPU index first, as
   the images do; it is much smaller:
    ```bash
    pip install torch --index-url https://download.pytorch.org/whl/cpu      # optional, CPU only
    pip install -r setup/requirements.txt
    ```
3. Download the FastText model for language identification, at the revision the Docker image pins, into
   `models/`, and link it where the batch stages look for it:
    ```bash
    mkdir -p models
    wget "https://huggingface.co/facebook/fasttext-language-identification/resolve/3af127d4124fc58b75666f3594bb5143b9757e78/model.bin" -O models/lid.176.bin
    echo "8ded5749a2ad79ae9ab7c9190c7c8b97ff20d54ad8b9527ffa50107238fc7f6a  models/lid.176.bin" | sha256sum -c -
    ln -s models/lid.176.bin lid.176.bin
    ```
    The file is the Hub's `model.bin`: the NLLB fastText language-identification model, 1.18 GB, CC BY-NC 4.0.
    It is saved under the name the code expects; it is not the 126 MB fastText `lid.176.bin`. `build_record.py`,
    `score_record.py` and the service read `$MODEL_DIR/lid.176.bin` (`MODEL_DIR` defaults to `models/` in the
    checkout); the batch classification reads `[CLASSIFY] FASTTEXT_MODEL` (`lid.176.bin`, from the folder it runs
    in). The image does the same, with the file checked against its size and SHA-256 (the `FASTTEXT_REVISION` and
    `FASTTEXT_SHA256` build arguments in the [Dockerfile](../Dockerfile)).
4. For the LayoutReader reading order only (the batch's default extraction method, and `/process` on ALTO), get
   LayoutReader's `v3` scripts at the commit the image pins:
    ```bash
    git init _layoutreader && cd _layoutreader
    git remote add origin https://github.com/FreeOCR-AI/layoutreader.git
    git sparse-checkout set v3
    git fetch --depth 1 origin 3b46ee82cd02dcea94ee4064152e5f4de91e205e && git checkout FETCH_HEAD
    cd .. && mv _layoutreader/v3 ./ && rm -rf _layoutreader
    ```
    Building and scoring records need neither these scripts nor the LayoutReader model.

The perplexity model, Qwen2.5-0.5B, and the LayoutReader model (`hantian/layoutreader`) are downloaded from the
Hugging Face Hub the first time they are used, into the Hugging Face cache (`HF_HOME`). `models/`, `v3/` and
`lid.176.bin` are ignored by git.

> [!NOTE]
> **Docker on Linux: run as yourself.** The published images are `ghcr.io/ufal/atrium-ocr-postprocess:<version>`
> (the batch pipeline) and `ghcr.io/ufal/atrium-ocr-postprocess-api:<version>`, where `<version>` is the release
> without its leading `v`. `./data` is part of the clone and belongs to you, while the images run as uid 10001 by
> default: `docker-compose.yml` runs the services as `user: "${ATRIUM_UID:-10001}:0"`, so put your uid in `.env`
> once — `echo "ATRIUM_UID=$(id -u)" >> .env`. With `docker run`, pass `--user "$(id -u):0"`. Docker Desktop
> (macOS, Windows) needs neither.

The batch image passes its arguments to `run_pipeline.py` (`docker run IMAGE --config /data/config.txt`). Its entry
point, `container_entrypoint.py`, names `run_pipeline.py` by its absolute path. A first argument that names a shell
or Python runs that program instead (`docker run IMAGE /bin/sh job.sh`), so a job script can run in the image. Only
those interpreters run. The pipeline starts its stages by name from `/app`, the image's `WORKDIR`, so a job script
that runs it changes there first.

> [!NOTE]
> `alto-tools` needs no install step. The statistics and text-extraction code paths this
> pipeline uses are **vendored** in [alto_tools.py](../alto_tools.py) — see [Vendored code](development.md#vendored-code).

## Build the record from docproc: `build_record.py`

In the AMČR pipeline this tool builds the record from the stored docproc (`atr/docproc-json`): the ATR's for a
scanned document, digital-convert's for a born-digital one, and both for a mixed document. `build_record.py` is the
command line of `POST /build_record`. The examples read the sample docprocs in `tests/fixtures/docproc/` and write
into `out/`:

```bash
python3 build_record.py tests/fixtures/docproc/scan.atr.docproc.json --doc-id CTX000000001 \
    --out-dir out --paradata-dir out/paradata
python3 build_record.py tests/fixtures/docproc/rich.digital-convert.docproc.json --doc-id CTX000000002 \
    --out-dir out --paradata-dir out/paradata
python3 build_record.py tests/fixtures/docproc/mixed.atr.docproc.json \
    --text-layer-docproc tests/fixtures/docproc/mixed.digital-convert.docproc.json \
    --doc-id CTX000000003 --out-dir out --paradata-dir out/paradata          # a mixed document
```

With AMČR's seed instead of `--doc-id` (`--seed seed.json`: `doc_id`, `source.sha512`, `filename`, `media_type`), the
record carries the identity of the original. The record holds `source` (the seed's identity, `origin`,
`page_count`, `language`), a `pages[]` row for every page of the original (`content_status`, the canvas), `lines[]`
from 1 per page in docproc's reading order (each with its `block`, `text_source` and `bbox_precision`) and
`content.text`, whose passages follow the blocks: a block's lines on consecutive lines, a blank line between
blocks and between pages. Every block needs an integer `readingOrder`, or the build fails (`invalid_docproc`). A
table without a `cellGrid` gives its rows from its `content`, an HTML table or a pipe table, one line per row with
its cells joined by a tab, as a grid does; markup that yields no row fails the build. Every line and page is then
scored with the models of `score_record.py`, and the document passes
run over the whole record, as in the batch pipeline.

**A mixed document.** When digital-convert found pages that need the ATR, the whole document went through the ATR,
and the ATR's docproc is the stored one; digital-convert's docproc comes beside it with `--text-layer-docproc`. The
record keeps the text layer's exact lines on the pages digital-convert could read (`text_source: text-layer`), each
linked to the ATR block that holds it. It takes the ATR's lines on the pages the ATR was asked to read, the forced
pages, and in ATR blocks no kept line falls into, such as a figure's text (`text_source: atr`). The order is the
ATR's. Its `source.origin` is `digital` while any text-layer line is kept. The paradata name digital-convert's
docproc by its SHA-512 as not stored, and the forced pages as the parameter `atr_pages`
([docproc_merge.py](../docproc_merge.py)).

**A build fails as a whole.** A docproc it cannot read completely fails the build: a page neither listed nor routed
`empty`, a block whose text could not be read, digital-convert's docproc with pages that need the ATR sent alone,
two docprocs that do not describe the same pages or the same page sizes, and seed page rows the original does not
have. Then nothing is written, the exit status is 1, and the run's paradata (`--paradata-dir`, default `paradata/`
in the folder it runs in) say `action_status: failed`. An input file that cannot be opened, or a seed that is not
JSON, is exit status 2, before any paradata are written. What docproc gives and how it is read:
[service/README.md](../service/README.md#building-the-record-post-build_record).

`--no-score` builds the record without scoring its lines, to inspect what docproc gives; the pipeline scores every
line.

## Score an existing record: `score_record.py`

A record to score again, or one built with `--no-score`, is scored by `score_record.py`, the command line of
`POST /score_record`. Both run [record_scoring.py](../record_scoring.py):

```bash
python3 score_record.py out/CTX000000001.document.json --paradata-dir out/paradata      # in place
python3 score_record.py out/ --out-dir scored/ --scores --paradata-dir out/paradata      # a folder; scored copies and their answers
python3 score_record.py out/CTX000000001.document.json --pages 1 --paradata-dir out/paradata   # only these pages, by the record's own keys
```

Each line with text is scored as it is, not re-read, split or reordered, whatever its text source, and the document
passes run over the record's lines. The record gets `lines[].categ`, `quality_score` and `lang`, and
`pages[].quality_score` and `quality_band`, on the rows it already has; an empty page gets no page score. `--scores`
also writes `<doc>.scores.json`: the endpoint's answer without the record (`cleaned_lines`, `pages`,
`limits_applied`). The run's paradata go to `--paradata-dir` (default `paradata/`) and name the record read and
written by SHA-512; the record file is byte for byte the one they name.

The models are the service's, without LayoutReader; `GPT2_MODEL_NAME` picks the perplexity model. The service's
`MAX_PAGES` and `MAX_LINES_PER_PAGE` do not apply. Exit status: 0 when every record was scored. It is 1 when one was
not (a file that is not a record, a page key it lacks); the others are still scored. It is 2 for a path that does not
exist, or a folder without records.

## Run the whole pipeline

The batch pipeline reads folders of OCR output and text-bearing files, for research collections and for measuring
the categories. It is not the AMČR pilot's path, which builds each record from docproc: a batch run goes on past a
file it cannot read ([A file that cannot be read](#a-file-that-cannot-be-read)). The examples read the samples in
`data_samples/` and, with the shipped `setup/config.txt`, write their outputs there too; copy the config and point
its folders elsewhere (`--config`) to keep the committed samples as they are.

The [run_pipeline.py](../run_pipeline.py) orchestrator runs every stage sequentially
(**split → statistics → text extraction → classification → aggregation**). At the end it
**merges all per-stage paradata** logs into a single run summary. The summary describes every stage, the
intermediate file formats produced, and the components every stage used, with their licences (see
[Paradata logging](reference/paradata.md)).

```bash
python3 run_pipeline.py                      # all settings from config.txt
python3 run_pipeline.py --method glm         # override just the extraction backend
python3 run_pipeline.py --method json-keys --input-dir data_samples/JSON   # generic OCR JSON
python3 run_pipeline.py --method text-lines  # PDF/DOCX/TXT/... from [PIPELINE].INPUT_DIR_TEXT
python3 run_pipeline.py --skip-split         # PAGE_ALTO already populated
python3 run_pipeline.py --dry-run            # print the resolved plan, run nothing
```

* **Configuration:** every setting is read from [config.txt](../setup/config.txt)
(section `[PIPELINE]`, with `INPUT_CSV` taken from `[EXTRACT]`). Precedence is
**CLI flag > config value > built-in default**. Point at a different config with `--config`
or the `LANGID_CONFIG` environment variable.
* **Extraction method:** `[PIPELINE] METHOD` selects the **Step 3** backend —
`alto-tools`, `layoutreader` (**default**), or `glm` for ALTO XML; `json-keys` for generic OCR
JSON; `text-lines` for every other text-bearing format. The method also selects the
Step 1/2 scripts for its input format. The choice shows in the merged component list: a
LayoutReader run lists LayoutLMv3 (**CC BY-NC-SA 4.0**) besides the FastText weights
(**CC BY-NC 4.0**) every run lists.
* **`--input-csv`:** the page statistics CSV. Step 2 writes it, and Steps 3 and 4 read it: every
extractor and `classify_TEXT.py` take `--input-csv`. Without the flag the ALTO and JSON methods read
`[EXTRACT].INPUT_CSV` and `[CLASSIFY].INPUT_CSV`. The `text-lines` method uses its own CSV,
`[EXTRACT].INPUT_CSV_TEXT` (`data_samples/text_stats.csv`), which the orchestrator passes to Steps 3 and 4, so a
text-lines run does not overwrite the ALTO methods' `data_samples/test_alto_stats.csv`.
* **text-lines extras:** without `--input-dir` it reads `[PIPELINE].INPUT_DIR_TEXT`
(`data_samples/TEXT`); `--source-origin ocr:<engine>` reaches the split stage of every method.
* **Failures:** a stage in which a document, a page or a CSV failed exits 1, with `action_status: failed` in
its paradata; so does a stage that stops on an exception (its paradata name it), and an extractor given a page
list without a page. The pipeline stops at that stage, still merges the paradata of the stages that ran (the
failed one included) and exits 1. Its run summary then says `failed` and names the reason (`error`), even when
the stage that stopped wrote no paradata. An output an earlier run already wrote, and that is still current, is
resumed: that is not a failure.
* **Output:** a merged `<YYMMDD-HHmmss>-<8 hex>_ocr-postprocess_pipeline-run.json` in `--paradata-dir`
(`[PIPELINE].PARADATA_DIR`, default `paradata/`), where every stage writes its own log too: the summary's own UTC `run_id` and the first 8 hex digits
of its `run_uuid`, so two runs started in the same second do not overwrite each other's summary.

> [!NOTE]
> Every stage — Step 1 (`page_split.py` / `text_split.py`) included — writes its own paradata
> log, so a full run merges **five** logged stages, and the dry-run tags all five `[paradata]`.
> The merged component list is the **union** of the components used across all stages.

> [!TIP]
> Prefer to inspect or re-run a single stage? The individual scripts below remain fully usable on
> their own — the orchestrator simply calls them in order.

## Step 1: split documents into pages

First, ensure you have a directory  containing your document-level input files. This script
will split them into individual page-specific files — it supports **both** ALTO XML and generic
JSON, dispatched automatically by file extension. Every other text-bearing format goes through
[`text_split.py`](#any-other-text-bearing-input) instead (`--method text-lines`).

```
python3 page_split.py <input_dir> <output_dir>
```

Each page-specific file retains the header from its original source document.

### ALTO XML input

* **Input:** `../ALTO/` (input directory with ALTO XML documents)
* **Output:** `../PAGE_ALTO/` (output directory with ALTO XML files split into pages)

> [!NOTE]
> `page_split.py` splits every ALTO version: the namespace is the root element's (v2, v3 — what
> the ATRIUM ABBYY exports use — v4, BnF), and each page file keeps it. A `.xml` whose root is not a
> namespaced `<alto>` (PAGE XML, TEI, namespace-less ALTO) gives no pages and fails, with its root
> named; the [text-lines method](#any-other-text-bearing-input) reads those. A document that fails or
> gives no pages fails the stage: the others are still split, and the exit status is 1. A re-split
> replaces a document's page files: pages the input does not yield are removed, also when the
> input fails. Tesseract numbers its ALTO pages from 0 (`PHYSICAL_IMG_NR="0"`), so its page
> files are `<doc>-0.alto.xml`, `<doc>-1.alto.xml`, …

Example of the output directory with divided per-page XML files: [PAGE_ALTO](../data_samples/PAGE_ALTO) .

```
PAGE_ALTO/
├── <file1>
│   ├── <file1>-<page>.alto.xml
│   └── ...
├── <file2>
│   ├── <file2>-<page>.alto.xml
│   └── ...
└── ...
```

### Generic JSON input

Real OCR/Doc-AI engines don't agree on how they represent multi-page documents. The JSON
path is therefore detected heuristically, without assuming one vendor's schema. It looks for a nested page-list
container (e.g. Azure Document Intelligence's/docTR's `pages` array) or a flat element list
tagged with a per-item page field (e.g. AWS Textract). When neither pattern is found, each file is
one page (e.g. pero-ocr, OCR.space).

* **Input:** `../JSON/` (input directory with generic JSON OCR-engine documents)
* **Output:** `../PAGE_JSON/` (output directory with JSON files split into pages)

```
PAGE_JSON/
├── <file1>
│   ├── <file1>-<page>.json
│   └── ...
├── <file2>
│   ├── <file2>-<page>.json
│   └── ...
└── ...
```

### Any other text-bearing input

```
python3 text_split.py <input_dir> <output_dir> [--source-origin ocr:<engine>]
```

The `<format>-2-txt` step for everything that is not ALTO or json-keys JSON: **PDF** (text
layer), **DOCX**, **ODT/ODS/ODP**, **XLSX**, **PPTX**, **EPUB**, **RTF**, **HTML/XHTML** and
**hOCR**, **PAGE XML**, **TEI/TEITOK**, the OCR exports **ABBYY FineReader XML**, **DjVuXML** and
**Tesseract TSV**, any other XML, **JSON/JSONL**, **CSV/TSV**, **Markdown**, **SRT/WebVTT**
subtitles, **EML/MBOX** e-mail and **plain text** in UTF-8/16/32 or a legacy code page (cp1250
first). A **gzip/bzip2/xz**-compressed file is read through (`scan.txt.gz`), and a **ZIP of
per-page files** — a Transkribus or eScriptorium export — is one multi-page document. Formats
are recognised by **content**, not by extension, so a misnamed file is still read correctly and
an unreadable one is refused with a reason.

Every file becomes an ordered list of **pages**, each an ordered list of **lines**. A page is a
real page where the format has one (PDF, PAGE XML, hOCR, ALTO, DOCX/ODT page breaks). Otherwise
it is the format's natural block: a sheet, a slide, a JSON child object, a JSONL record, an EPUB
chapter, a form-feed section of a text file. A line is the format's own unit: a physical
line, a paragraph, a table cell or a spreadsheet row. The standard behind each format, the tools
that write it and what this repo keeps of it
([Formats and their standards](text_inputs.md#formats-and-their-standards)), the full
per-format matrix, the normalisation rules, the limits and the reason codes are in
**[docs/text_inputs.md](text_inputs.md)**.

* **Input:** `../TEXT/` (any mix of the formats above — example: [data_samples/TEXT](../data_samples/TEXT))
* **Output:** `../PAGE_TEXT/` — `<doc_id>/<doc_id>-<n>.txt` per page, plus two reports:
  * `ingest_report.csv`: one row per input file, with its status (`ok` / `partial` / `error` /
    `ignored`) and reason code, the detected kind and encoding, page/line counts and the
    `source.origin` recorded;
  * `pages_report.csv`: one row per page, with its original label (sheet name, PDF page label,
    JSON page number, bundle member) and, for PDFs, the text-layer class (`none` / `garbled` /
    `ocr` / `digital`), a needs-OCR reason and report-only flags (`mojibake_cp1252`,
    `mirrored_text=N`, `rotated_text=N`).

A file that cannot be read **fails the stage**: images (`image_needs_ocr`), legacy
`.doc/.xls` (`legacy_office_unsupported`), encrypted, corrupt, empty or oversized files are
listed with their reason, get no pages and no record, the other files are still read, and the stage
exits 1. So does a file whose reading left content out or recovered it (recovered XML, a skipped bundle
member, a stray CSV quote, dropped characters, a bad JSONL record: `content_lost`). A file whose undecodable
bytes became U+FFFD (`decode_replacement`) is `partial`: written and processed downstream, its reason
listed, without failing the stage. What a reader leaves out by design (page headers and footers, e-mail
attachments, the metadata files of a ZIP bundle) is recorded in the paradata `limits` (`sampled`).
PDFs are read in an isolated child process with a timeout, ZIP containers and compressed files are
checked against bomb caps before anything is unpacked, and XML with entity declarations is refused.
A re-run never leaves stale pages of a document that now fails, and a page directory is only ever
replaced when it holds nothing but that document's page files. DOCX/ODT footnotes end the page
that cites them (`[TEXT_INGEST].NOTES`). All caps live in `[TEXT_INGEST]` in
[config.txt](../setup/config.txt) ; each can also be set as the environment variable
`ATRIUM_TEXT_INGEST_<KEY>`, which wins over the file (the full list is
[the runbook's limits](../service/README.md#limits)).

```
PAGE_TEXT/
├── ingest_report.csv
├── pages_report.csv
├── <file1>
│   ├── <file1>-1.txt
│   └── ...
└── ...
```

### Where the input came from: `source.origin`

This is the pipeline's **first** stage to see the original file, so when
`[DOCUMENT].JSON_DIR` is configured it is also the first writer of the record's `source`
block (`sha512`, `filename`, `media_type`, `page_count`, `origin`). `source` is
immutable: the first writer wins. The record holds the origin as `digital`, `atr` or `legacy`, and each line gets the matching `text_source` (`text-layer`,
`atr`, `legacy`). The tables below give the input's own spelling, which `document_hook.record_origin()` maps:
`digital-born-*` is `digital`, `ocr:`/`vlm:` is `atr`, `ABBYY-ALTO` is `legacy`. A value that matches no known
prefix leaves the record without an origin, so it warns.

| Input    | Default `origin` | Meaning                                                                                          |
|----------|------------------|--------------------------------------------------------------------------------------------------|
| ALTO XML | `ABBYY-ALTO`     | ALTO from the ABBYY toolchain the extractors already assume (see `extract_LytRdr_ALTO_2_TXT.py`) |
| JSON     | `ocr:generic`    | Generic OCR/Doc-AI export whose specific engine the file does not name                           |

For `text_split.py` the default is **truthful per format**. The OCR outputs are `ABBYY-ALTO` (ALTO), `ocr:page-xml`,
`ocr:hocr`, `ocr:abbyy-finereader`, `ocr:djvu`, `ocr:tesseract`, `ocr:pdf-text-layer` (a PDF whose text is an
invisible OCR layer under the page image) and `ocr:generic` (TXT, Markdown, CSV/TSV, JSON/JSONL, TEI, XML,
subtitles). An ALTO or hOCR file that names its engine in its header gets that engine instead (`ocr:tesseract`,
`ocr:pero`, `ocr:kraken`, `ocr:transkribus`, `ocr:ocrd`, …). A ZIP bundle takes its members' origin. Born-digital
documents are `digital-born-<kind>` (DOCX, ODT/ODS/ODP,
XLSX, PPTX, EPUB, RTF, plain HTML, e-mail, a PDF with visible text). This tool writes the positional blocks of every
record it builds, born-digital ones included. In the AMČR pipeline the record is built from docproc instead
([`build_record.py`](#build-the-record-from-docproc-build_recordpy)). `--source-origin ocr:<engine>` overrides the
default when the files are known OCR output, and `[DOCUMENT].SOURCE_ORIGIN_BY_KIND` does so per kind:
`xlsx = ocr:generic, pptx = ocr:generic`. For text-lines the precedence is CLI flag > env var >
`SOURCE_ORIGIN_BY_KIND` > `SOURCE_ORIGIN` > per-format default
([provenance in the input reference](text_inputs.md#6-provenance-sourceorigin)).

Override it when the engine **is** known (`ABBYY-ALTO`, `ocr:<engine>`, `vlm:<engine>`):

```
python3 page_split.py <input_dir> <output_dir> --source-origin ocr:pero
```

Also settable as `[DOCUMENT].SOURCE_ORIGIN` in [`setup/config.txt`](../setup/config.txt)
or via the `DOCUMENT_SOURCE_ORIGIN` env var, so orchestrated `run_pipeline.py` runs
(which invoke this script with no extra CLI flags) can set it too. Precedence: CLI flag >
env var > config value > per-format default.

## Step 2: build the page statistics

Next, use the output directory from Step 1 as the input for this script to generate a
foundational CSV statistics file.

```
python3 alto_stats_create.py <input_dir> -o output.csv     # ALTO XML
python3 json_stats_create.py <input_dir> -o output.csv     # generic JSON (json-keys)
python3 text_stats_create.py <input_dir> -o output.csv     # text-lines
```

The three builders write the same columns. `text_stats_create.py` takes the document id from the
`<doc_id>/` folder, so ids containing `-` stay whole. It counts non-blank lines as `textlines`,
words as `strings` and PDF image objects as `illustrations`.

A page file that cannot be read (or, for text-lines, has no page number) fails the stage: its document gets
no row at all, the other documents' rows are written, and the exit status is 1. A `pages_report.csv` that is there
but cannot be read fails the whole stage, which writes no CSV: the illustrations it counts, and the page labels Step 3
of text-lines takes from it, are not guessed.

The columns are listed in [the output reference](reference/outputs.md#step-2-page-statistics).

The element counting is powered by the alto-tools statistics code (https://github.com/cneud/alto-tools),
**vendored** in [alto_tools.py](../alto_tools.py) (Apache-2.0) — see [Vendored code](development.md#vendored-code).
No external binary is called and nothing is downloaded at run time.

* **Input:** `../PAGE_ALTO/` (input directory with ALTO XML files split into pages from Step 1)
* **Output:** `output.csv` (table with page-level statistics and paths to ALTO files)

> [!IMPORTANT]
> This statistics table is the basis for subsequent processing steps.
> Example: [test_alto_stats.csv](../data_samples/test_alto_stats.csv) .

## Step 3: extract the text

This script runs in parallel (using multiple CPU cores) to extract text from ALTO XMLs into `.txt` files.
It reads the CSV from Step 2 — `--input-csv <stats.csv>`, else `[EXTRACT].INPUT_CSV` — and every
extractor keeps document ids such as `0001` as text. A page whose `.txt` is older than its input page
file is extracted again on the next run; one that is current is skipped (resume). A page that fails fails
the stage: its text from an earlier run is removed, its document gets no record, the other pages are still
extracted, and the exit status is 1.

* **Input 1:** `output.csv` (from Step 2)
* **Input 2:** `../PAGE_ALTO/` (input directory with ALTO XML files split into pages from Step 1)
* **Output:** `../PAGE_TXT/` or `../PAGE_TXT_LR/` (directory containing raw text files)

Choose the method by the input and by the hardware you have:

| Method                     | Best for                  | Runs on         | Key feature                                                                                                                                              |
|----------------------------|---------------------------|-----------------|----------------------------------------------------------------------------------------------------------------------------------------------------------|
| **LayoutReader** (default) | Multi-column layouts      | **GPU**         | Reconstructs natural reading order and handles hyphenated words.                                                                                         |
| **alto-tools**             | Fast, large-scale batches | **CPU**         | High speed, low memory usage for raw content overview.                                                                                                   |
| **GLM** (LLM-based)        | Degraded or complex scans | **GPU** (48GB+) | Generative OCR directly from images; patches transcription errors.                                                                                       |
| **json-keys**              | Generic OCR-engine JSON   | **CPU**         | Schema-agnostic text-key walk; Azure/Textract-style page detection.                                                                                      |
| **text-lines**             | Any other text file       | **CPU**         | PDF/DOCX/ODT/XLSX/PPTX/EPUB/RTF/HTML/hOCR/PAGE/TEI/ABBYY/DjVu/Tesseract/CSV/MD/SRT/EML/TXT, compressed or zipped → pages × lines, recognised by content. |

### LayoutReader method (the default)

> [!CAUTION]
> The model responsible for spatial layout analysis requires a GPU to run efficiently.

```
python3 extract_LytRdr_ALTO_2_TXT.py
```

Uses the LayoutReader framework ([FreeOCR-AI/layoutreader](https://github.com/FreeOCR-AI/layoutreader), its `v3`
scripts, with the `hantian/layoutreader` model) to extract the text and bounding boxes
of XML elements (specifically, `<TextLine>` elements containing `String`s with `CONTENT` attribute). It reconstructs
the reading order of lines (columns-friendly) and handles words split between two lines, adding the full form of the
word. It groups page contents into paragraphs based on the vertical spread of text lines.

Example of per-page text files: [PAGE_TXT_LR](../data_samples/PAGE_TXT_LR) .

```
PAGE_TXT_LR/
├── <file1>
│   ├── <file1>-<page>.txt
│   └── ...
├── <file2>
│   ├── <file2>-<page>.txt
│   └── ...
└── ...
```

### alto-tools method

> [!NOTE]
> The method is CPU-bound and faster than the LayoutReader method, but the text lines may not be in the correct
> reading order, and full forms of hyphenated split words are not reconstructed.

```
python3 extract_ALTO_2_TXT.py
```

Uses the `alto-tools` text extractor (https://github.com/cneud/alto-tools) — **vendored** in
[alto_tools.py](../alto_tools.py) (Apache-2.0), see [Vendored code](development.md#vendored-code) — to extract text lines from
XML elements directly, with no post-processing. Suitable for a quick overview of raw text content.
The output is byte-identical to what the upstream `alto-tools -t` command line produced.

Example of per-page text files: [PAGE_TXT](../data_samples/PAGE_TXT) .

```
PAGE_TXT/
├── <file1>
├── <file2>
│   ├── <file2>-<page>.txt
│   └── ...
└── ...
```

### GLM method

> [!WARNING]
> The method is GPU-bound, slower than the LayoutReader method, and requires a `gpuram48G` card.

```
python3 extract_LLM_ALTO_2_TXT.py
```

Uses the GLM-4v-9b multimodal large language model (https://huggingface.co/THUDM/glm-4v-9b) to perform generative OCR directly from
page images, prompted as `Transcribe all text on this page exactly as it appears`. The script
trims whitespace and resizes high-resolution images to fit model constraints.

> [!NOTE]
> This method is significantly slower than parsing XML but often yields higher quality text for complex
> layouts or degraded scans. It patches the transformers configuration to run the GLM-4v architecture.

Example of per-page text files: [PAGE_TXT_LLM](../data_samples/PAGE_TXT_LLM) .

```
PAGE_TXT_LLM/
├── <file1>
├── <file2>
│   ├── <file2>-<page>.txt
│   └── ...
└── ...
```

### json-keys method (generic JSON)

> [!NOTE]
> Use this method with the [Generic JSON input](#generic-json-input) split from Step 1 —
> the other three methods above all consume ALTO XML instead.

```
python3 extract_JSON_2_TXT.py
```

Reads each page's generic OCR/Doc-AI JSON and walks a whitelist of informative keys
(`content`, `text`, `line`, `word`, ... — no assumption about a particular vendor's schema
beyond "text lives under a key named roughly `text`/`line`/`word`"). It yields the page's text
in document order, each text once at line granularity (see the note below). This is the **Extraction Layer**: it
makes no other change to the JSON and does not know about `doc.json` at all.

Example input: [data_samples/JSON](../data_samples/JSON) (an Azure-style `analyzeResult.pages` document).

> [!NOTE]
> json-keys re-serialises each split page **with its document header**, but reads only the page. It reads the
> page object a page file holds (not Azure's whole-document `analyzeResult.content`) and each text once at line
> granularity: a line's `words[]` are not repeated after it, and AWS Textract's `WORD` blocks are dropped when
> `LINE` blocks exist. These are the rules the [text-lines method](#text-lines-method) uses for the same JSON. On
> real AWS Textract responses and Microsoft's Azure example result both methods give exactly the engine's `LINE`s
> per page.

```
PAGE_TXT_JSON/
├── <file1>
│   ├── <file1>-<page>.txt
│   └── ...
├── <file2>
│   ├── <file2>-<page>.txt
│   └── ...
└── ...
```

#### Accreting into the document record

When [`[DOCUMENT].JSON_DIR`](reference/paradata.md) (or the `DOCUMENT_JSON_DIR` env var) is
configured, a second, separate **Accretion Layer** runs after extraction. For every document,
it reads back that document's already-written `.txt` pages and merges them into
`<doc_id>.document.json`: a `pages[]` row per page (`page_index`, `page`, `content_status`) and the whole
`content` block. The extraction method is recorded in the run's paradata, not in the record. Every other block is
left untouched. With no record on disk yet, the record is created holding just this contribution. The other three
extraction methods above do the same. A page whose text cannot be read back is left out of `pages[]`.

`--force-single-page` is a **document-assembly policy**, not an extraction-rule change — it
only decides how many `pages[]` rows describe the pages already extracted above:

```
python3 extract_JSON_2_TXT.py --force-single-page
```

|                       | `pages[]` shape                                                                                                                             | `content.text`                                                           |
|-----------------------|---------------------------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------|
| default               | one row per source page (`page: "1"`, `"2"`, ...)                                                                                           | always the full document: every page's text concatenated in source order |
| `--force-single-page` | every source page collapses into **one** row (`page: "1"`)                                                                                  | unchanged — same joined text either way                                  |

`--force-single-page` can also be set as a config-file default —
`[EXTRACT].FORCE_SINGLE_PAGE_JSON = true` in [`setup/config.txt`](../setup/config.txt) — so
`run_pipeline.py` orchestrated runs (which invoke this script with no extra CLI flags) can
still opt in. The CLI flag takes precedence over the config value when both are given.

### text-lines method

> [!NOTE]
> Use this method with [`text_split.py`](#any-other-text-bearing-input) output from Step 1
> and `text_stats_create.py` from Step 2.

```
python3 extract_TEXT_2_TXT.py [--input-csv CSV] [--output-dir DIR] [--lines-dir DIR]
```

Prepares each page's text for categorization. Lines are normalized (NFC; control, zero-width
and bidi characters removed; soft hyphens resolved). Blank lines are dropped
(`[TEXT_INGEST].KEEP_BLANK_LINES`). Any line longer than `[TEXT_INGEST].MAX_LINE_CHARS`
(default 1000) is wrapped at a word boundary, because one giant paragraph would otherwise pad a
whole perplexity batch to the model's full context. A paragraph, cell or physical line otherwise
stays **one line**.

* **Output:** `../PAGE_TXT_TEXT/<file>/<file>-<page>.txt` (what Step 4 reads)
* **Output:** `../DOC_LINES_TEXT/<file>.csv`: the **line table**, i.e. the input's ordered
  text lines as CSV rows (`file,page_num,line_num,text,page_label`) before any categorization.
  Its `page_num`/`line_num` are exactly the numbers Step 4 gives the same lines in `DOC_LINE_CATEG`.
  The script refuses to write it into the `DOC_LINE_CATEG` directory.

Page files in any encoding are accepted, so a hand-made directory of page TXT files works
with `--skip-split`. With `[DOCUMENT].JSON_DIR` set, `pages[]` and `content` are accreted like the other
methods. A page, a line table or a document record that fails fails the stage (exit code 1): that document
gets no line table and no record, and the others are still written.

## Step 4.1: classify lines

This script reads the extracted text files, batches lines together, and runs the FastText and
Qwen2.5-0.5B models. It uses a CPU/GPU split architecture:

* A single dedicated GPU worker holds the only Qwen2.5-0.5B instance and processes perplexity
  batches to prevent VRAM OOM errors. A batch that does run out of memory is **split in halves and retried**. A
  line that fails even on its own, or that is longer than the model's token window (it would be scored on its
  start only), fails its document, as the service refuses it. So does a line longer in bytes than the window when
  the tokenizer cannot count its tokens.
* Multiple CPU workers (up to `WORKERS_MAX`, default 32) read files, run the pre-filter, FastText and the
  structural signals, and submit text batches to the GPU worker via a shared queue. CPU workers poll the
  result dictionary while the GPU processes, running **language identification** concurrently.

> [!WARNING]
> The **first** item of the `EXPECTED_LANGS` list should be the most expected language in the processed collection: it
> is the default replacement of unknown language predictions.

```bash
python3 classify_TEXT.py [--input-csv <stats.csv>]

```

* **Input 1:** `../PAGE_TXT/` from Step 3
* **Input 2:** `output.csv` from Step 2 (`--input-csv`, else `[CLASSIFY].INPUT_CSV`)
* **Output:** `DOC_LINE_CATEG/` (`[CLASSIFY] OUTPUT_LINES_LOG`) containing per-document **CSVs** (e.g., [DOC_LINE_CATEG](../data_samples/DOC_LINE_CATEG))
* **Exit status:** non-zero when the stage did not complete: a document failed (a listed page without its text, a
  line the model could not score whole, an error), the GPU worker was lost, or the scoring constants are invalid. The
  documents that were classified are kept, the failed ones are in the paradata's `skipped_files_detail`, and the
  paradata say `failed`. A document whose output is current is resumed, not failed.

> [!TIP]
> This script is resume-capable. If interrupted, run it again: documents whose output CSV is at least as new as all
> of their page texts are skipped. A document with a page text newer than its output (re-ingested, re-extracted) is
> classified again. A document's rows are built in `<doc>.csv.part` and renamed once the document is complete. A
> `<doc>.csv` that exists is therefore a finished one, and a run that died leaves nothing a resume could mistake for
> it. Output CSVs of documents that are not in the page CSV are listed in a warning, never deleted:
> `aggregate_STAT.py` aggregates every CSV in the directory. The Step 3 extractors resume the same way, page by page.
> Steps 1 and 3 rewrite a page file only when its content changed, so a full re-run over unchanged inputs skips
> everything again.

The columns, the diagnostic flags and what they mean are in
[the output reference](reference/outputs.md#step-41-per-line-categories); the rules behind `categ` in
[How a line is categorised](categorization_logic.md).

Example of per-document CSV files: [DOC_LINE_CATEG](../data_samples/DOC_LINE_CATEG) by Qwen2.5-0.5B
and [DOC_LINE_CATEG_gpt](../data_samples/DOC_LINE_CATEG_gpt) by distilgpt2.

```
DOC_LINE_CATEG/
├── <docname1>.csv
├── <docname2>.csv
└── ...
```

## Step 4.2: aggregate page statistics

This script processes the `DOC_LINE_CATEG/` directory with CSV files in chunks to produce
final page-level statistics. It is CPU-bound and parallelized with `ProcessPoolExecutor`.

```
python3 aggregate_STAT.py
```

* **Input:** `DOC_LINE_CATEG/` (directory with CSV files from the previous step)
* **Output 1:** `samples_page_stats.csv` (configurable via `OUTPUT_STATS`) — global page-level summary across all documents
* **Output 2:** `DOC_LINE_STATS/` (configurable via `OUTPUT_DOC_DIR`) — per-document **CSVs** with the same schema
* **Exit status:** 1 when a CSV cannot be read whole (a malformed row included) or holds no rows, named in the
  paradata (its document gets no page stats and no record), and when there is no CSV to aggregate

The page-level schema is in [the output reference](reference/outputs.md#step-42-page-statistics).

To aggregate a whole collection again from its classified line tables, with the category ratios, use
`tools/page_stats_rerun.sh`. It is a SLURM job that writes next to the old outputs, never over them.
`tools/page_stats_check.py` then compares the two and writes a report: the pages in each, every old column, the
ratios, the per-document files and the run's skips.

Totals are integers and the category ratios are rounded to 4 decimal places; the averages are written as
computed, unrounded.

* *Examples*: [arup_page_stats_SHORT.csv](../data_samples/arup_page_stats_SHORT.csv), [arub_page_stats_SHORT.csv](../data_samples/arub_page_stats_SHORT.csv)
  (excerpts of an older run, without the category ratios; see [data_samples](../data_samples/README.md))

Example of per-document aggregate CSV files: [DOC_LINE_STATS](../data_samples/DOC_LINE_STATS) by Qwen2.5-0.5B
and [DOC_LINE_STATS_gpt](../data_samples/DOC_LINE_STATS_gpt) by distilgpt2:

```
DOC_LINE_STATS/
├── stats_<docname1>.csv
├── stats_<docname2>.csv
└── ...
```

This is the end of the batch pipeline. The page statistics show, page by page, how many lines are **Clear**,
**Noisy** and **Trash** ([arup_page_stats_SHORT.csv](../data_samples/arup_page_stats_SHORT.csv) is an example). A
page with mostly **Clear** lines is ready for further processing. A page without **Clear** lines and with many
**Trash** lines may be handwriting, or a poor scan: a basis for choosing pages for manual correction or a later
re-recognition campaign. No stage of this tool re-reads a page.

## A file that cannot be read

A file, a page or a line that cannot be read or scored writes nothing partial on any path. Building a record fails as
a whole. A batch stage processes its other inputs, then fails (exit status 1, `action_status: failed` in its
paradata), and the pipeline stops there; an output an earlier run wrote, and that is still current, is resumed, not
failed. A stage that stops on an exception says `failed` too, and so does an extractor given a page list without a
page, or with a row that lacks its file, page or path.

| Path                                    | What it does                                                                                                                                                                                                                                                                                                                                                                                            |
|-----------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `build_record.py`, `POST /build_record` | fails the build and writes nothing: exit status 1 with `action_status: failed` in the paradata, or 422 ([Build the record](#build-the-record-from-docproc-build_recordpy))                                                                                                                                                                                                                              |
| `score_record.py`, `POST /score_record` | a record that cannot be scored is exit status 1, with `action_status: failed` in the paradata, and the others are still scored; the service answers 413 or 422                                                                                                                                                                                                                                          |
| the batch stages                        | a file, a page or a CSV that cannot be read fails the stage: it gets no output and no record, the others are processed, and the exit status is 1; so does a read that left content out or recovered it (`content_lost`); a read whose undecodable bytes became U+FFFD is `partial` and does not fail                                                                                                    |
| Step 4.1, classification                | a document that fails (a listed page without its text, a line the model cannot score whole, an error) is listed in the paradata (`skipped_files_detail`), and the stage exits non-zero once the others are classified                                                                                                                                                                                   |
| Step 3, LayoutReader                    | a page whose ALTO cannot be read, or that runs out of GPU memory at the smallest window, fails, and with it the stage                                                                                                                                                                                                                                                                                   |
| `POST /process`                         | a file that cannot be read is 422, one over a cap 413; a page out of LayoutReader's memory, a ZIP member over its size cap and capped spreadsheet repeats fail the call (422 `limit_exceeded`); a read that left content out or recovered it is 422 `content_lost`; a read whose undecodable bytes became U+FFFD answers 200, and what a reader leaves out by design is in `limits_applied` (`sampled`) |

The reason codes and the caps are in [docs/text_inputs.md](text_inputs.md) and in the runbook's
[limits](../service/README.md#limits).

## Call the service instead

The service, `service/text_api.py`, runs the same categoriser with the same `setup/config.txt` and the same
default perplexity model (Qwen2.5-0.5B). Both run the CPU pre-filter first, so a numeric, code-like or blank line
is answered `Non-text` or `Empty` without a model call.

`POST /process` takes ALTO XML, plain text, OCR JSON and every text-lines format (PDF, DOCX, ODT, XLSX, PPTX,
EPUB, RTF, HTML/hOCR, PAGE XML, TEI, ABBYY/DjVu XML, Tesseract TSV, Markdown, CSV/TSV, JSONL, SRT/VTT, EML/MBOX,
compressed files and ZIP bundles). A text with form feeds, a paged JSON and a document come back page by page
(`page` on every line, a `pages` summary). A file of a kind the service does not read is a 415
`unsupported_media_type`, a supported file that cannot be read is a 422, and one over a `[TEXT_INGEST]` cap is a
413 `limit_exceeded`. `POST /build_record` builds a record from docproc, as `build_record.py` does, and
`POST /score_record` scores the lines of a record in place.

Endpoints, fields, errors and limits: the **[service documentation](../service/README.md)**.

## The command line and the service

The command line (`run_pipeline.py` and its stages, `build_record.py`, `score_record.py`) and the service
(`service/text_api.py`) share their parts: the readers (`text_formats.py`, `page_split.json_pages`), the split-word merge
(`text_util.merge_split_words`), the scorer (`classify_TEXT.score_line`), the record scoring
(`record_scoring.py`) and the record writer (`document_hook.py`). The same input gives the same pages, lines and
categories, except where this table says otherwise.
[tests/test_cli_service_parity.py](../tests/test_cli_service_parity.py) runs the batch's own functions and the
service on the same ALTO, text, JSON and record inputs. It compares `(page, line_num, text)`, the categories and the
page scores, and it covers ALTO without coordinates, a LayoutReader out of memory, the page score's precision and the
perplexity model. [tests/test_build_record.py](../tests/test_build_record.py) builds the same records with
`build_record.py` and `POST /build_record` and compares them and their paradata.

| What                                                        | Command line                                                                                                                                                                                                                     | Service                                                                                                       | Why they differ                                                                                                                                                                    |
|-------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| How much per run                                            | folders of documents                                                                                                                                                                                                             | one page or document per request                                                                              | the service is stateless                                                                                                                                                           |
| ALTO XML of several pages                                   | split into pages (`page_split.py`)                                                                                                                                                                                               | classified as one flattened page; with a record sent or `include_record`, refused: 422 `unattributable_pages` | the service cannot say which page a line came from, and writes nothing it cannot attribute                                                                                         |
| ALTO reading order                                          | `--method layoutreader` (default), `alto-tools` or `glm`                                                                                                                                                                         | `reading_order=layoutreader` (default) or `alto`; `alto` gives the lines of `alto-tools`                      | GLM needs about 48 GB of GPU memory                                                                                                                                                |
| Plain text                                                  | a form feed starts a page (`text_split.py`)                                                                                                                                                                                      | the same pages                                                                                                |                                                                                                                                                                                    |
| OCR JSON of several pages                                   | pages by `page_split.py`                                                                                                                                                                                                         | the same pages                                                                                                |                                                                                                                                                                                    |
| Other text-bearing files                                    | `--method text-lines`                                                                                                                                                                                                            | `task_type=document`                                                                                          |                                                                                                                                                                                    |
| A read that left content out                                | the document fails (`content_lost`): records, rows, members or pages skipped, repeated cells capped, XML recovered, a CSV re-read without its quoting, characters dropped; a text with U+FFFD for undecodable bytes is `partial` | 422 `content_lost`; the U+FFFD text passes, as on the command line                                            | the same rule (`document_hook.CONTENT_LOSS_NOTES`)                                                                                                                                 |
| A part not read by design                                   | page headers and footers, e-mail attachments, a ZIP bundle's metadata files: in the paradata `limits` (`sampled`)                                                                                                                | the same, in `limits_applied` and the paradata                                                                | the same rule (`document_hook.NOT_READ_NOTES`)                                                                                                                                     |
| The kind of a file                                          | the method, for the whole run                                                                                                                                                                                                    | `task_type`; `auto` routes `.txt` and `.json` by name and every other file by its bytes                       |                                                                                                                                                                                    |
| Blank lines                                                 | an `Empty` row, numbered with the rest (below)                                                                                                                                                                                   | the same                                                                                                      |                                                                                                                                                                                    |
| The document passes                                         | applied by the batch stages, `build_record.py` and `score_record.py` (identical-text vote, surrounded Trash, page context, inverted-scan sweep)                                                                                  | applied by `/build_record` and `/score_record`; not by `/process`, which answers each line on its own         | they need the whole document                                                                                                                                                       |
| Line fields                                                 | the CSV columns of [Step 4.1](reference/outputs.md#step-41-per-line-categories)                                                                                                                                                  | the JSON fields of `AltoLine`: fewer, some renamed ([mapping](reference/outputs.md#the-services-line-fields)) | the JSON keeps what a client reads                                                                                                                                                 |
| A page's `quality_score`                                    | the mean of its `Clear` and `Noisy` lines (`aggregate_STAT.py`)                                                                                                                                                                  | the same; 4 decimals on both                                                                                  |                                                                                                                                                                                    |
| ALTO without size or coordinates                            | kept: a missing value counts as 0                                                                                                                                                                                                | the same                                                                                                      |                                                                                                                                                                                    |
| LayoutReader out of memory                                  | at the smallest window, the page fails: no text is written for it                                                                                                                                                                | the call fails: 422 `limit_exceeded`                                                                          | the same (D13); the ALTO's own order is `alto-tools` / `reading_order=alto`, asked for                                                                                             |
| LayoutReader not installed                                  | the `layoutreader` method stops at its start                                                                                                                                                                                     | `reading_order=layoutreader` is refused: 501 `dependency_missing`                                             | the same: never the ALTO order under LayoutReader's name                                                                                                                           |
| LayoutReader windows                                        | `[EXTRACT] LR_CHUNK_SIZE`, `LR_MIN_CHUNK_SIZE` (350, 50)                                                                                                                                                                         | the `LR_CHUNK_SIZE`, `LR_MIN_CHUNK_SIZE` environment settings (350, 50)                                       | set per deployment                                                                                                                                                                 |
| The perplexity model                                        | `[CLASSIFY] MODEL_NAME`                                                                                                                                                                                                          | `GPT2_MODEL_NAME`, else `[CLASSIFY] MODEL_NAME`                                                               |                                                                                                                                                                                    |
| Perplexity batch                                            | `[CLASSIFY] BATCH_SIZE` (128 lines)                                                                                                                                                                                              | `PPL_BATCH_LINES` (32 lines)                                                                                  | a dedicated GPU against one shared with page-classification                                                                                                                        |
| Page-relative perplexity blend                              | `[CLASSIFY] PAGE_PPL_BLEND_ENABLE` (off)                                                                                                                                                                                         | not applied                                                                                                   | it needs the whole page's lines; off by default                                                                                                                                    |
| Where the input came from                                   | `--source-origin`, else `DOCUMENT_SOURCE_ORIGIN`, else `[DOCUMENT] SOURCE_ORIGIN`                                                                                                                                                | `[DOCUMENT] SOURCE_ORIGIN` only                                                                               | a batch names its collection's origin                                                                                                                                              |
| One page per document                                       | `extract_JSON_2_TXT.py --force-single-page`                                                                                                                                                                                      | none                                                                                                          | a batch option for legacy collections                                                                                                                                              |
| The page of an upload                                       | the file's own page number                                                                                                                                                                                                       | `page`, the record's key for a one-page upload                                                                |                                                                                                                                                                                    |
| A JSON or text upload, no `page`, a record of several pages | —                                                                                                                                                                                                                                | refused: 422 `unattributable_pages`                                                                           | the upload says nothing about its page                                                                                                                                             |
| A compressed ALTO (`.alto.xml.gz`)                          | read by the shared reader as a document (`--method text-lines`): no reading-order model                                                                                                                                          | the same (`task_type=document`)                                                                               | the same: the ALTO stages take `*.xml`                                                                                                                                             |
| Page statistics, reports                                    | CSV files                                                                                                                                                                                                                        | not returned                                                                                                  | batch outputs                                                                                                                                                                      |
| The record                                                  | `[DOCUMENT] JSON_DIR`, with a baseline there or without                                                                                                                                                                          | `document_json` in and out; `include_record=true` returns a new one when none is sent                         |                                                                                                                                                                                    |
| Building the record from docproc                            | `build_record.py`                                                                                                                                                                                                                | `POST /build_record`                                                                                          |                                                                                                                                                                                    |
| Scoring a record                                            | `score_record.py`                                                                                                                                                                                                                | `POST /score_record`                                                                                          | the service applies `MAX_PAGES` and `MAX_LINES_PER_PAGE`                                                                                                                           |
| Paradata                                                    | a file in `paradata/`                                                                                                                                                                                                            | the response's `paradata`, a `CreateAction`                                                                   | the same `parameters` (`reading_order`, `pages`, `scored`) and `config` but the entry point's `command`/`endpoint`; checked for the record builder by `tests/test_build_record.py` |

**A blank line** is not an element of the ALTO: the extraction writes one where the page's layout breaks. The
`layoutreader` method writes one where the next line in reading order starts more than 1.5 line heights below the
previous one. It also writes one where the next line starts more than one line height above it (a new column).
`alto-tools` writes one before each `<TextBlock>`. In a text-lines input it is a line with nothing visible on it
(empty, or only spaces, control
characters or zero-width spaces), such as an empty paragraph of a DOCX; both sides keep those only with
`[TEXT_INGEST] KEEP_BLANK_LINES = true`.
## Ask a decision model about lines: `tools/decide_lines.py`

Parked during the AMČR pilot: not part of the pipeline or the service.

An offline research tool. It has no service counterpart. It changes no category, record, rule or default: its answers
go to files of their own. It reads either the per-line CSVs of [Step 4.1](#step-41-classify-lines) (`--input`) or
records 2.0 (`--records`), and scores every line again with the pipeline's scorer (`classify_TEXT.score_line`).

* **A CSV** keeps the scorer's model-derived inputs (FastText's label and score, the perplexity), so its rows are
  re-scored from them, as the offline re-scorer does.
* **A record** keeps only `categ`, `quality_score` and `lang`, so its lines are scored the way the record builder
  scored them: the pre-filter, FastText and the perplexity model of the service (loaded once, so `--records` runs
  with `--workers 1`), the scorer, and the record's document passes, run again for the flags that say which pass
  changed a line. Every line with text is scored, whatever its text source; a block scored as one unit
  (`unit: "block"`) is not a line and is never asked.

Lines the pre-filter settles (`Empty`, `Non-text`) are skipped. Without `--decide` it calls no model. It tags the lines
the rules are least sure of (the figures are those of the shipped `setup/config.txt`):

| Tag | The line                                                                                                                                                                              |
|-----|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| S1  | has at most 3 words (`ISOLATED_CHAR_MIN_TOKENS`) and no Czech diacritics, and is stored `Clear` or `Noisy`                                                                            |
| S2  | fired a late gate ([9a–9f](reference/categorization_rules.md)), and its own verdict is not `Trash`                                                                                    |
| S3  | has a score, before it is clamped into its band, within `--margin` of 0.55 (`CATEG_TRASH_SCORE_MAX`), or a `valid_word_ratio` within `--margin` of 0.85 (`MOSTLY_READABLE_VALID_MIN`) |
| S4  | is neither Czech nor Slovak to FastText, at an `orig_lang_score` of at least `--foreign-min`, and is stored `Noisy`                                                                   |
| S5  | was changed by a document pass (`pp_dedup`, `pp_surrounded_trash`, `pp_inverted_run`, `pp_page_context`)                                                                              |

"Stored" is the category in the CSV or the record; "its own verdict" is the new score's, before any document pass. A
line whose category after the passes differs from the stored one is counted as drift: the input was written by other
code, constants or model numbers than the run's.

```bash
python3 tools/decide_lines.py --input data_samples/DOC_LINE_CATEG --out-dir /tmp/select
python3 tools/decide_lines.py --records data_samples/RECORD --out-dir /tmp/select-records
python3 tools/decide_lines.py --input <DOC_LINE_CATEG dir> --gold tools/gold/sidecars/issue30_gold_2067.csv \
    --out-dir <dir> --workers 8
```

It writes to `--out-dir`. `DOC_LINE_DECIDE_SELECT.csv` has one row per tagged line: its key, tags, stored and new
category, the cascade's reason, the scores, the language, the late gates that fired, the document-pass flags and the
text. `decide_lines_counts.json` has the lines of each tag, the overlaps, the drift and the block units, and names the
constants file and the gold sidecar by file name and SHA-512. With `--gold`, only the gold documents and lines are read
(keyed `file`, `page_num`, `line_num`, which a record of the batch path keeps as its `page` and `line`), and each tag's
stored categories are compared with `gold_categ`. The run's paradata go to `paradata/`.

**`--decide`** asks a decision model at `POST /v1/systemone` on `--url`, through
[decision_client.py](../decision_client.py) (vendored from page-classification). The model gets the text only: the
line, its uncorrected text when that differs, up to two non-empty lines before and after it on the same page, and
FastText's raw label. No rule signal is sent. Every line asked (all scored lines, or those `--gold`, `--tags-only`
and `--sample-rate` leave) gets the questions of [decisions/line_quality.v2.json](../decisions/line_quality.v2.json):

* ten yes/no degradation factors, each a reader's view of what a rule detector measures: stray symbols, digits in
  words, repeated characters, too few vowels, letter strings that are not words, misplaced capitals, misread letters,
  split or merged words, letter shapes no word uses (`f_inverted_letters`, what an upside-down or mirrored line
  gives), nearly every letter wrong (`f_script_misread`, what handwriting read as print gives);
* `f_foreign`: another language than Czech or Slovak, context for S4 rather than damage;
* a score from 0 (garbage) to 4 (clean).

Every question is about the text. The page's orientation and its script are its form, read from the image by
atrium-page-classification; the two symptom factors name a pattern in the text and assert nothing about the page.

A line tagged S1–S5 is also asked, in the same request, the category choice of
[decisions/line_category.v1.json](../decisions/line_category.v1.json): `Clear`, `Noisy`, `Trash` or `Non-text`, with
their definitions from `atrium_vocab.py`. Both files are written from the code by
`python3 tools/decide_lines.py --write-question-sets`, in the layout of
[decisions/question_set.schema.json](../decisions/question_set.schema.json), each with the SHA-512 digest of the
request it sends.

```bash
export DECISION_MODEL_URL=<server>
python3 tools/decide_lines.py --input data_samples/DOC_LINE_CATEG --out-dir /tmp/decide \
    --decide --model <model> --served-on ufal-endpoint
```

| Option                          | Default                                     | What it does                                                                                                                                   |
|---------------------------------|---------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------|
| `--input`, `--records`          | one of them                                 | a `DOC_LINE_CATEG` folder or one CSV, or a folder of records 2.0 (`*.json`) or one record (`--recursive` takes subfolders too)                 |
| `--out-dir`                     | required                                    | where the outputs go                                                                                                                           |
| `--config`                      | `LANGID_CONFIG`, else `setup/config.txt`    | the constants and languages of the new score, the file the batch stages and the service read                                                   |
| `--gold`                        | none                                        | a gold sidecar (`file,page_num,line_num,gold_categ`): only its lines                                                                           |
| `--margin`, `--foreign-min`     | 0.05, 0.85                                  | S3 and S4                                                                                                                                      |
| `--workers`                     | 1                                           | CSVs scored in parallel, without `--decide` only; `--records` runs with 1                                                                      |
| `--limit-docs`                  | every document                              | the first N documents                                                                                                                          |
| `--tags-only`                   | off                                         | `--decide`: only the S1–S5 lines                                                                                                               |
| `--sample-rate`, `--seed`       | every line, 420                             | `--decide`: a share in (0, 1] of the lines otherwise asked, by a hash of the seed and the line's key (a `sampled` note in `limits`)            |
| `--accept-at`, `--review-below` | none                                        | `--decide`: the table's category `lane`, by its confidence (below)                                                                             |
| `--resume`                      | off                                         | `--decide`: continue `--out-dir`, asking only the documents that have no answers yet; without it, an earlier run there stops the run           |
| `--url`, `--model`              | `DECISION_MODEL_URL`, `DECISION_MODEL_NAME` | `--decide`: the server and the model; both are needed                                                                                          |
| `--model-revision`              | empty                                       | the served build or Hugging Face revision, for the paradata                                                                                    |
| `--served-on`                   | `local` for a loopback URL, else `other`    | `cluster-job`, `ufal-endpoint`, `local` or `other`: where the lines went, in the summary instead of the URL                                    |
| `--timeout`, `--retries`        | `DECISION_TIMEOUT_S`, else 60; 2            | seconds per request; repeats of a request the server answered with 429 or 5xx, or could not be reached                                         |
| `--no-proxy`                    | off                                         | ignore the proxy environment variables                                                                                                         |

**The lane.** With `--accept-at` and `--review-below`, the category's confidence puts each asked line of the table in
a lane: `accept` at or above `--accept-at`, `review` below `--review-below`, `escalate` in between. Give both or
neither, each in [0, 1], and `--review-below` no higher than `--accept-at`. Otherwise the run stops before the first
request (exit status 2). Set them on development data, for one model revision and one wording of the questions. They
are recorded in the paradata, and the answers do not depend on them.

The outputs of `--decide`, in `--out-dir`:

* `line_quality.v2.line.answers.jsonl` and `line_category.v1.line.answers.jsonl`: one line per document, in the
  format of [decisions/answers.schema.json](../decisions/answers.schema.json). A line names the document by its
  `doc_id` (and the original's file name and SHA-512 when the record carries them) and each answered line by the
  record's key,
  `page` and `line`, with its S1–S5 tags (`selected_by`) and the model's probabilities: for each yes/no question the
  probability of yes, for the score each level's and the expected one, for the category each option's and the most
  probable one. It holds nothing about the run: no model, server, status, latency or path.
* `DOC_LINE_DECIDE.csv`: the evaluation view, one row per line asked. It holds the key, the tags, the stored, new and
  gold categories, the rules' raw score, the rules' view of each factor (`R_*`), the model's probability of each
  (`P_*`), the expected score `E_quality` and `quality` (`E_quality` / 4), `damage_index` (the mean probability of the
  ten factors), the category with its probabilities, `confidence` and `lane`, and the text.
* `DOC_LINE_DECIDE.summary.json`: each factor's agreement with the rules' view (not with gold); the score against
  `gold_categ` beside the rules' raw score (Spearman, AUC); per tag, how often the category agrees with the stored
  one, with the gold lines it fixed and broke (McNemar's exact test); and this run's requests: where they were
  served (`--served-on`), their statuses, the latency, the input tokens, and the documents answered, resumed and
  failed.
* `paradata/<YYMMDD-HHmmss>_ocr-postprocess.json`: the run, as
  [atrium-project#84](https://github.com/ufal/atrium-project/issues/84) decisions 1, 2 and 4 set it. `config` holds
  only what shaped the answers: the model and its revision, and on `--records` the perplexity model that scored the
  lines (`model_name`, as `classify_TEXT.py` records it); `parameters` the two sets, the margins, the sampling, the
  lanes and the selection rule with its statement, so a line without an answer reads as not selected, not as a gap;
  `limits` the `--sample-rate` draw (`sampled`); `inputs` and `outputs` name every file read and written (the
  question sets, the constants file, the CSVs or records, the gold sidecar; the answers, the table and the summary)
  by file name and SHA-512. It lists the `decision_model` component, and on `--records` FastText and the perplexity
  model ([the components a run lists](reference/paradata.md#the-components-a-run-lists)). The URL is recorded
  nowhere.

A document whose requests do not all succeed, or a record that is not 2.0, gets no answers and no table rows. It is
listed among the paradata's skipped files, the run goes on, and it exits 1 at the end; `--resume` asks only the
documents still missing. Exit status 2 is a wrong option or an input without CSVs or records. The three sample
documents are public; which archive text may go to which server is not settled
([atrium-project#83](https://github.com/ufal/atrium-project/issues/83)).
