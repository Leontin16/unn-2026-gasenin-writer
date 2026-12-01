"""Extract readable chapter text from supported document attachments."""

import zipfile
from io import BytesIO
from xml.etree import ElementTree


def extract_document_text(filename: str, content: bytes) -> str:
    suffix = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if suffix in {"txt", "md"}:
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ValueError("Файл должен быть сохранён в кодировке UTF-8.") from error
    elif suffix == "docx":
        text = _extract_docx(content)
    else:
        raise ValueError("Поддерживаются только файлы .docx, .txt и .md.")
    text = text.strip()
    if not text:
        raise ValueError("В документе не найден текст.")
    return text


def _extract_docx(content: bytes) -> str:
    namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    try:
        with zipfile.ZipFile(BytesIO(content)) as archive:
            document = ElementTree.fromstring(archive.read("word/document.xml"))
    except (KeyError, zipfile.BadZipFile, ElementTree.ParseError) as error:
        raise ValueError("Не удалось прочитать DOCX-файл.") from error

    paragraphs: list[str] = []
    for paragraph in document.iter(f"{namespace}p"):
        value = "".join(node.text or "" for node in paragraph.iter(f"{namespace}t"))
        if value:
            paragraphs.append(value)
    return "\n".join(paragraphs)
