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
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from langgraph.checkpoint.memory import MemorySaver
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
    print(vectorstore)
    return vectorstore

messages = []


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

@tool
def search_my_notes(query: str) -> str:
    """Search my personal knowledge base for information."""
    results = vectorstore.similarity_search(query, k=3)
    return "\n\n".join(
        f"[{doc.metadata['title']}]: {doc.page_content}"
        for doc in results
    )


def answer_agent_structured(query: str, vectorstore: InMemoryVectorStore) -> None:

    if not messages:
        messages.append(SystemMessage(
            content="Eres un asistente de la knowledge base estructurado. Responde de manera profesional usando el contexto provisto cuando sea necesario."
        ))

    turn = messages + [
        HumanMessage(
            content=f"Pregunta: {query}"
        )
    ]

    # 3) Invocación usando el modelo con output estructurado
    # 'structured_model.invoke(turn)' devolverá directamente una instancia de AgentResponseSchema
    agent = create_agent(
        model=model,
        tools=[search_my_notes],
        system_prompt="Analiza archivos de código de forma objetiva y devuelve el diagnóstico solicitado.",
        response_format=Agent_Response,
        checkpointer=MemorySaver()
    )
    response: Agent_Response = agent.invoke({"messages": turn})

    # Actualizar historial
    messages.append(HumanMessage(content=texto))
    result = agent.invoke({"messages": messages})
    messages = result["messages"]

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

