"""Tests for text and DOCX chapter imports."""

import unittest
import zipfile
from io import BytesIO

from bot.document_parser import extract_document_text


class DocumentParserTests(unittest.TestCase):
    def test_reads_utf8_text_file(self) -> None:
        self.assertEqual(extract_document_text("chapter.txt", "Привет".encode()), "Привет")

    def test_rejects_unsupported_extension(self) -> None:
        with self.assertRaisesRegex(ValueError, "Поддерживаются"):
            extract_document_text("chapter.pdf", b"data")

    def test_extracts_paragraphs_from_docx(self) -> None:
        xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:body><w:p><w:r><w:t>Первая строка</w:t></w:r></w:p>"
            "<w:p><w:r><w:t>Вторая строка</w:t></w:r></w:p></w:body></w:document>"
        )
        stream = BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr("word/document.xml", xml)
        self.assertEqual(
            extract_document_text("story.docx", stream.getvalue()), "Первая строка\nВторая строка"
        )


if __name__ == "__main__":
    unittest.main()
