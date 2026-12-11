from app.core.errors import AppError


class NoExtractableText(AppError):
    def __init__(self) -> None:
        super().__init__(
            "no_extractable_text",
            "This PDF looks like an image. Please upload a text PDF or DOCX.",
            422,
        )


class UnreadableDocument(AppError):
    def __init__(self) -> None:
        super().__init__(
            "unreadable_document", "We couldn't read this file. Try another copy.", 422
        )
