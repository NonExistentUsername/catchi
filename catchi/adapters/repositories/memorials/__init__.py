from catchi.adapters.repositories.memorials.interfaces import IMemorialRepository
from catchi.adapters.repositories.memorials.local_file_repository import (
    LocalFileMemorialRepository,
)

__all__ = ["IMemorialRepository", "LocalFileMemorialRepository"]
