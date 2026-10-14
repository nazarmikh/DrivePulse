"""Decorate existing evidence backends without changing structured-tool behavior."""
class RetrievalBackend:
    def __init__(self, evidence_backend, index):
        self.evidence_backend = evidence_backend
        self.index = index

    def __getattr__(self, name):
        return getattr(self.evidence_backend, name)

    def search_knowledge(self, query, top_k, drive_model=None):
        return self.index.search(query, top_k, drive_model)
