from retrieval.chroma_backend import ChromaBackend
from retrieval.graph_backend import GraphBackend
from retrieval.service import RetrievalService

retrieval_service = RetrievalService(backends=[ChromaBackend(), GraphBackend()])
