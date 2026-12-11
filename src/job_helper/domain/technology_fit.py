"""Compara el stack que se detecta en una oferta con el stack del perfil."""

import re
from fractions import Fraction

from job_helper.domain.offer import Offer
from job_helper.domain.profile_terms import ProfileTerms
from job_helper.domain.text_match import normalize

# Además del vocabulario del perfil, detectamos tecnologías habituales que la
# oferta puede pedir aunque falten en el perfil. Una familia de alias cuenta una vez.
_TECHNOLOGIES = {
    "Python": (),
    "Java": (),
    "JavaScript": ("JS", "ECMAScript"),
    "TypeScript": ("TS",),
    "Golang": ("Go language",),
    "Rust": (),
    "C++": (),
    "C#": ("C sharp",),
    "PHP": (),
    "Ruby": (),
    "Scala": (),
    "Kotlin": (),
    "PowerShell": (),
    "Bash": (),
    "Node.js": ("NodeJS",),
    "React": ("React.js", "ReactJS"),
    "Vue.js": ("Vue", "VueJS"),
    "Angular": ("AngularJS",),
    ".NET": ("dotnet", "ASP.NET"),
    "FastAPI": (),
    "Flask": (),
    "Django": (),
    "SQL": (),
    "T-SQL": ("Transact-SQL",),
    "PostgreSQL": ("Postgres",),
    "Microsoft SQL Server": ("SQL Server", "MSSQL"),
    "MySQL": (),
    "MongoDB": (),
    "Redis": (),
    "Snowflake": (),
    "Databricks": (),
    "Spark": ("PySpark", "Apache Spark"),
    "Pandas": (),
    "Git": (),
    "GitHub": (),
    "GitHub Copilot": (),
    "GitHub Actions": (),
    "Jenkins": (),
    "Terraform": (),
    "Docker": (),
    "Kubernetes": ("K8s",),
    "CI/CD": ("CI / CD",),
    "AWS": ("Amazon Web Services",),
    "Amazon Bedrock": ("Bedrock",),
    "Amazon SageMaker": ("SageMaker",),
    "Google Cloud": ("GCP", "Google Cloud Platform"),
    "Vertex AI": (),
    "Azure": ("Microsoft Azure",),
    "Azure Functions": (),
    "Azure API Management": (),
    "Microsoft Graph": (),
    "Power Platform": ("Microsoft Power Platform",),
    "Power Apps": ("PowerApps",),
    "Power Automate": (),
    "Power BI": (),
    "Copilot Studio": ("Microsoft Copilot Studio",),
    "Dataverse": (),
    "SharePoint": ("SharePoint Online",),
    "Salesforce": (),
    "Power Pages": (),
    "n8n": (),
    "Botpress": (),
    "Zapier": (),
    "Make.com": ("Integromat",),
    "UiPath": (),
    "Workato": (),
    "Lovable": (),
    "Antigravity": ("Google Antigravity",),
    "REST APIs": ("REST API", "API REST", "APIs REST", "RESTful API", "RESTful APIs"),
    "GraphQL": (),
    "JSON": (),
    "Webhooks": ("webhook",),
    "LLM": ("LLMs", "large language model", "large language models"),
    "OpenAI": ("OpenAI API",),
    "Azure OpenAI": (),
    "Claude": ("Anthropic", "Anthropic Claude"),
    "Mistral": ("Mistral AI",),
    "Gemini": ("Google Gemini",),
    "Prompt engineering": (
        "ingeniería de prompts",
        "ingénierie des prompts",
        "prompt design",
    ),
    "LangChain": (),
    "LangGraph": (),
    "Multi-agent systems": ("multiagent systems", "sistemas multiagente"),
    "LlamaIndex": (),
    "CrewAI": (),
    "MCP": ("MCPs", "Model Context Protocol"),
    "RAG": ("retrieval-augmented generation", "retrieval augmented generation"),
    "GraphRAG": (),
    "Vector databases": (
        "vector database",
        "bases de datos vectoriales",
        "base de datos vectorial",
        "bases de données vectorielles",
    ),
    "Pinecone": (),
    "Qdrant": (),
    "pgvector": (),
    "Hugging Face": ("HuggingFace",),
    "PyTorch": (),
    "TensorFlow": (),
    "ElevenLabs": (),
    "Genesys": (),
    "STT": ("speech-to-text", "speech to text"),
    "TTS": ("text-to-speech", "text to speech"),
}
_ALIASES = {
    normalize(alias): name
    for name, aliases in _TECHNOLOGIES.items()
    for alias in (name, *aliases)
}

_REQUIREMENTS_HEADING = re.compile(
    r"\b(?:(?:main|technical|minimum) requirements|(?:required|minimum) qualifications|"
    r"what you bring|what we['’]re looking for|must[- ]haves?|"
    r"requisitos (?:tecnicos(?: imprescindibles)?|imprescindibles|esenciales|obligatorios)|"
    r"competences requises|qualifications requises)\b"
    r"|\bque (?:perfil )?buscamos\?"
    r"|\b(?:requirements|qualifications|requisitos|exigences)\b(?= *[:\n])"
)
_OPTIONAL_OR_OTHER_HEADING = re.compile(
    r"\b(?:nice[- ]to[- ]haves?|preferred qualifications|requisitos (?:valorables|deseables)|"
    r"se valorara especialmente|competences souhaitees|ce que nous offrons|"
    r"what we offer|que ofrecemos|our benefits|salary range)\b"
)
_ALTERNATIVE = re.compile(r",? *(?:or|o|ou|and/or|y/o|et/ou)")
_GO = re.compile(r"(?<!\w)(?:Go|GO)(?!\w)")


def _technology_pattern(aliases: dict[str, str]) -> re.Pattern[str]:
    # Un nombre específico como «Azure OpenAI» tiene prioridad sobre los dos sueltos.
    choices = "|".join(
        re.escape(alias) for alias in sorted(aliases, key=len, reverse=True)
    )
    return re.compile(rf"(?<!\w)(?:{choices})(?!\w)")


_CATALOG_PATTERN = _technology_pattern(_ALIASES)


def _technologies_in_profile(terms: tuple[str, ...]) -> set[str]:
    technologies = set()
    for term in terms:
        text = normalize(_GO.sub("Golang", term))
        if text == "go":
            text = "golang"
        found = {_ALIASES[match[0]] for match in _CATALOG_PATTERN.finditer(text)}
        if text:
            technologies.update(found or {text})
    return technologies


def _requirement_text(offer: Offer) -> str:
    description = "\n".join(
        normalize(_GO.sub("Golang", line)) for line in offer.description.splitlines()
    )
    heading = _REQUIREMENTS_HEADING.search(description)
    if heading:
        description = description[heading.end() :]
    end = _OPTIONAL_OR_OTHER_HEADING.search(description)
    if end:
        description = description[: end.start()]
    if heading is None:
        description = f"{_GO.sub('Golang', offer.title)} {description}"
    return normalize(description)


def _requirements(text: str, aliases: dict[str, str]) -> tuple[tuple[str, ...], ...]:
    groups: list[list[str]] = []
    previous_end = 0
    for match in _technology_pattern(aliases).finditer(text):
        gap = text[previous_end : match.start()].strip()
        if groups and _ALTERNATIVE.fullmatch(gap):
            groups[-1].append(aliases[match[0]])
        else:
            groups.append([aliases[match[0]]])
        previous_end = match.end()
    unique = tuple(dict.fromkeys(frozenset(group) for group in groups))
    # Si Python también es obligatorio, «Python o PowerShell» no exige nada más.
    return tuple(
        tuple(sorted(group))
        for group in unique
        if not any(other < group for other in unique)
    )


def technology_fit(offer: Offer, terms: ProfileTerms) -> tuple[Fraction, str]:
    """Fracción de requisitos técnicos cubiertos y explicación en el notebook."""
    mastered = _technologies_in_profile(terms.dominated)
    learning = _technologies_in_profile(terms.learning) - mastered
    aliases = _ALIASES | {normalize(name): name for name in sorted(mastered | learning)}
    requirements = _requirements(_requirement_text(offer), aliases)
    if not requirements:
        return Fraction(0), "sin tecnologías identificadas en la oferta"

    covered, in_progress, missing = [], [], []
    for alternatives in requirements:
        known = mastered.intersection(alternatives)
        learning_now = learning.intersection(alternatives)
        if known:
            covered.append(" o ".join(sorted(known)))
        elif learning_now:
            in_progress.append(" o ".join(sorted(learning_now)))
        else:
            missing.append(" o ".join(alternatives))

    details = [
        f"{label} ({', '.join(names)})"
        for label, names in (
            ("Dominadas", covered),
            ("En aprendizaje", in_progress),
            ("Sin coincidencia en el perfil", missing),
        )
        if names
    ]
    credit = len(covered) + len(in_progress) * Fraction(7, 10)
    return credit / len(requirements), ". ".join(details)
