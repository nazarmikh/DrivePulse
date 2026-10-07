# Evaluation

- `questions.json`: evaluation questions and expected evidence; starts as an empty array.
- `results/`: generated evaluation outputs, ignored except for `.gitkeep`.

Populate questions with stable identifiers, prompts, and the evidence needed to
support an answer. Define the record format and evaluation procedure when the
evaluation runner is implemented.
