# Knowledge

- `sources.json`: document URLs and source metadata; starts as an empty array.
- `documents/`: reference documents for ingestion.
- `processed/`: generated text and indexes; ignored by Git.

Add source records with a stable identifier, title, URL, and relevant metadata
when collecting documents. Define the ingestion format alongside its implementation.

The local `processed/` directory is created with this scaffold. Because it is
ignored, ingestion should create it as needed in fresh checkouts.
