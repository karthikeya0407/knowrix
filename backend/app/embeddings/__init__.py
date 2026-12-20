"""Embeddings: turning chunks (and later questions) into vectors that can be compared.

`base.EmbeddingModel` is what the rest of the application uses, so the model can be replaced
by changing a setting (`factory.create_embedding_model`). `fastembed_model` runs Hugging Face
models through ONNX Runtime; `hashing` is a tiny stand-in for tests. `validation` checks every
vector before it is stored, and `indexing` names the vector index each model needs.
"""
