"""Configuration profiles. APP_ENV picks one; secrets come from the environment."""

from app.services.pdf_parser import MAX_BYTES


class Config:
    # Largest request Flask accepts; anything bigger gets 413 before our code runs.
    # 1 MiB above the PDF limit leaves room for the job text and form overhead,
    # so a PDF slightly over 5 MiB still reaches the parser's friendly message.
    MAX_CONTENT_LENGTH = MAX_BYTES + 1024 * 1024


class DevelopmentConfig(Config):
    pass


class ProductionConfig(Config):
    pass


CONFIGS = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
}
