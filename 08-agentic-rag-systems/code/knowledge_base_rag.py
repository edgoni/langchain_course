import os

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.documents import Document
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage
from langchain_core.tools import tool
from langchain_core.vectorstores import InMemoryVectorStore
# Curso: ChatOpenAI + Azure embeddings. Con Gemini (sin AI_ENDPOINT) el tool-calling y embeddings no dan 400/404.
# from langchain_openai import AzureOpenAIEmbeddings, ChatOpenAI
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_huggingface import HuggingFaceEmbeddings
import sys

from pathlib import Path
from pydantic import BaseModel, Field

load_dotenv()


class Agent_Response(BaseModel):
    answer: str = Field(description="The answer to the question")
    used_knowledge_base: list[str] = Field(description="The knowledge base used to answer the question")
    sources: list[str] = Field(description="Lista de fuentes o metadatos de los documentos utilizados (si aplica).")


def get_markdown_files(directory: str) -> list[Document]:
    """Get all markdown files from a directory."""
    return [Document(page_content=f.read_text(encoding="utf-8"), metadata={"source": f.name}) for f in Path(directory).rglob("*.md")]

#model = ChatOpenAI(
#    model=os.getenv("AI_MODEL_LOCAL"),
#    base_url=os.getenv("AI_LOCAL_BASE"),
#    api_key=os.getenv("AI_LOCAL_API_KEY"),
#)

model_name = (
        os.getenv("GEMINI_MODEL")
        or os.getenv("AI_MODEL")
        or "gemini-3.8-flash"
    )

model = ChatGoogleGenerativeAI(
    model=	model_name,
    api_key=os.getenv("AI_API_KEY"),
)

structured_model = model.with_structured_output(Agent_Response)

def load_vectorstore(directory: str) -> InMemoryVectorStore:
    
    try:
        embeddings = GoogleGenerativeAIEmbeddings(
        model=os.getenv("AI_EMBEDDING_MODEL"),
        #base_url=os.getenv("AI_LOCAL_BASE"),
        api_key=os.getenv("AI_API_KEY"),
        )

        vectorstore = InMemoryVectorStore.from_documents(get_markdown_files(directory), embeddings)

    except Exception as e:
        print(f"Error al cargar el vectorstore: {e}")
        embeddings = HuggingFaceEmbeddings(
            model_name="BAAI/bge-m3",
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True},
        )
        vectorstore = InMemoryVectorStore.from_documents(get_markdown_files(directory), embeddings)

    return vectorstore

messages = []

from langchain_core.messages import SystemMessage, HumanMessage, AIMessage

messages = []  # historial del chat (no se usa para embeddings)

def answer_agent(query: str, vectorstore: InMemoryVectorStore) -> None:
    # 1) Búsqueda SOLO con la pregunta actual
    docs = vectorstore.similarity_search_with_score(query, k=2)
    content = []
    for doc, score in docs:
        print(f"* [SIM={score:3f}] {doc.page_content} [{doc.metadata}]")
        content.append(f"* {doc.page_content} [{doc.metadata}]")
    
    context = "\n\n".join(content)
    
    

    if not messages:
        messages.append(SystemMessage(
            content="Eres un asistente de la knowledge base. Usa el contexto recuperado de cada turno."
        ))

    turn = messages + [
        HumanMessage(
            content=f"Contexto (solo este turno):\n{context}\n\nPregunta: {query}"
        )
    ]

    # 3) El modelo ve TODO el hilo
    response = model.invoke(turn)
    
    messages.append(HumanMessage(content=query))

    messages.append(AIMessage(content=response.content))
    print(response.content)

def read_block() -> str | None:
    print("Pega el texto. Línea sola 'END' = enviar. Línea sola 'exit' = salir.")
    lines = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        stripped = line.strip()
        if stripped.lower() == "exit" and not lines:
            return None  # salir del programa
        if stripped.upper() == "END":
            break
        lines.append(line)
    return "\n".join(lines).strip()

def answer_agent_structured(query: str, vectorstore: InMemoryVectorStore) -> None:
    # 1) Búsqueda en el vectorstore
    docs = vectorstore.similarity_search_with_score(query, k=2)
    content = []
    sources_list = []

    for doc, score in docs:
        content.append(f"* {doc.page_content} [Fuente: {doc.metadata.get('source', 'Desconocida')}]")
        sources_list.append(doc.metadata.get('source', 'Desconocida'))

    context = "\n\n".join(content)

    if not messages:
        messages.append(SystemMessage(
            content="Eres un asistente de la knowledge base estructurado. Responde de manera profesional usando el contexto provisto cuando sea necesario."
        ))

    turn = messages + [
        HumanMessage(
            content=f"Contexto (solo este turno):\n{context}\n\nPregunta: {query}"
        )
    ]

    # 3) Invocación usando el modelo con output estructurado
    # 'structured_model.invoke(turn)' devolverá directamente una instancia de AgentResponseSchema
    response: Agent_Response = structured_model.invoke(turn)

    # Actualizar historial
    messages.append(HumanMessage(content=query))
    messages.append(AIMessage(content=response.answer))

    # --- 4) IMPRESIÓN ESTRUCTURADA Y VISUALMENTE LIMPIA ---
    print("\n" + "=" * 50)
    print("🤖 🗂️  RESULTADO DEL ASISTENTE AGENTIC RAG")
    print("=" * 50)
    print(f"📝 Respuesta:\n{response.answer}\n")
    print(f"🔍 ¿Usó Base de Conocimiento?: {'Sí' if response.used_knowledge_base else 'No'}")
    if response.sources:
        print(f"📚 Fuentes citadas: {', '.join(set(response.sources))}")
    print("=" * 50 + "\n")


if __name__ == "__main__":
    docs_dir = input("Introduce la ruta de la carpeta de los documentos: ")
    vectorstore = load_vectorstore(f"{docs_dir}")

    while True:
        texto = read_block()
        if texto is None:
            break
        if not texto:
            continue
        answer_agent_structured(texto, vectorstore)

#"What is the database about, can you find a common topic and infer a summary?"

# Where was No SQL invented, what programming language is it based on? And which applications does it have?

