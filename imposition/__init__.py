"""书刊拼版折手系统 (book imposition / folding engine)."""

__all__ = ["ImpositionService", "ImposeRequest"]


def __getattr__(name: str):
    if name in __all__:
        from . import service
        return getattr(service, name)
    raise AttributeError(name)
